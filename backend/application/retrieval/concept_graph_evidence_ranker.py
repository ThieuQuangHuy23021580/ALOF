"""Concept-graph-augmented evidence ranker.

This module provides a thin, deterministic re-ranker that takes the
output of :class:`HistoricalEvidenceBuilder._rank_interactions` and
adjusts each candidate's score with an additional signal derived from
the :class:`ConceptGraph`.

Why a separate ranker
---------------------
The historical evidence builder is the single source of truth for the
ALOF benchmark's baseline scoring.  Adding the graph signal directly
to it would change the baseline, which is unacceptable for
reproducibility.

By contrast, the ranker in this module is opt-in: callers compose it
after the baseline ranking.  When its graph weight is ``0.0`` (the
default) it returns the input ordering unchanged, so the baseline
behaviour is preserved by construction.  When the graph weight is
positive, the graph signal becomes a *bonus* added on top of the
baseline — it cannot remove evidence that the baseline selected, only
reorder what was already selected.

Design contract
---------------
- Pure function.  No I/O, no LLM, no logging.  Same input, same output.
- Read-mostly: the ranker reads from a ``ConceptGraphRepository``
  but never mutates it.
- Composable: the ranker accepts pre-computed scores, so it can be
  plugged into any existing ranker (baseline, A/B variant, etc.)
  without coupling to a specific implementation.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from backend.domain.knowledge.concept_graph_repository import (
    ConceptGraphRepository,
)


# Numerical defaults; tests may monkeypatch them.
_DEFAULT_DEPTH = 2
_DEFAULT_DECAY = 0.5
_DEFAULT_WEIGHT_FLOOR = 0.0


class ConceptGraphEvidenceRanker(BaseModel):
    """Re-rank a list of candidates using the concept graph.

    Parameters
    ----------
    repository:
        Source of the :class:`ConceptGraph`.  May be ``None``, in
        which case the ranker behaves as a pass-through (the graph
        weight has nothing to multiply against).
    graph_weight:
        Multiplier applied to the graph signal before it is added to
        the baseline score.  ``0.0`` (default) preserves the baseline
        ordering exactly.  Positive values inject the graph signal as
        a bonus.
    depth:
        Maximum number of hops the graph expansion will follow.  See
        :meth:`ConceptGraph.related_concepts`.
    decay:
        Per-hop multiplicative attenuation.  ``1.0`` disables decay;
        values in ``(0, 1)`` discount farther hops.
    include_prerequisite / include_parent / include_related /
    include_similar:
        Toggle which edge types participate.  Defaults match the
        natural use of the graph: prerequisites and parent/child
        relations are always considered; ``related`` and ``similar``
        add semantic noise that callers may want to disable.
    weight_floor:
        Drop neighbours whose accumulated score is below this
        threshold.  Same semantics as
        :meth:`ConceptGraph.related_concepts`.
    """

    repository: ConceptGraphRepository | None = None
    graph_weight: float = 0.0
    depth: int = _DEFAULT_DEPTH
    decay: float = _DEFAULT_DECAY
    include_prerequisite: bool = True
    include_parent: bool = True
    include_related: bool = True
    include_similar: bool = True
    weight_floor: float = _DEFAULT_WEIGHT_FLOOR

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        # Pydantic v2 strict mode refuses ``frozenset`` and similar
        # by default, but we never store them in this model.
        frozen=False,
    )

    # Cached expansion.  ``model_post_init`` invalidates this on
    # construction; ``invalidate_cache`` resets it after a manual
    # ``repository.set_graph`` call.
    _expansion_cache: dict[
        tuple[str, ...], dict[str, float],
    ] = {}

    def model_post_init(
        self,
        __context: object,
    ) -> None:
        super().model_post_init(__context)
        if self.graph_weight < 0.0:
            raise ValueError("graph_weight must be non-negative")
        if self.depth < 0:
            raise ValueError("depth must be non-negative")
        if not 0.0 < self.decay <= 1.0:
            raise ValueError("decay must be in (0, 1]")
        self.invalidate_cache()

    # ------------------------------------------------------------------
    # Cache management
    # ------------------------------------------------------------------

    def invalidate_cache(self) -> None:
        """Drop the cached expansion.

        Call after mutating the underlying ``ConceptGraph``
        repository (e.g. via
        :meth:`InMemoryConceptGraphRepository.set_graph`).
        """
        self._expansion_cache.clear()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def rerank(
        self,
        ranked: Sequence[
            tuple[object, float],
        ],
        query_concept_ids: Iterable[str],
    ) -> list[tuple[object, float]]:
        """Add the graph signal to a pre-computed ranking.

        Parameters
        ----------
        ranked:
            List of ``(item, baseline_score)`` pairs.  Order is
            irrelevant; the ranker sorts the output by the augmented
            score (ties broken by input order to keep results
            deterministic).
        query_concept_ids:
            Concept ids of the current task.  Used to seed the graph
            expansion.

        Returns
        -------
        list[tuple[object, float]]
            A new list, sorted by augmented score descending.  When
            ``graph_weight == 0.0`` the returned list is sorted by the
            baseline score and the per-item scores are unchanged.
        """
        query_ids = tuple(
            sorted({
                str(value)
                for value in query_concept_ids
                if value is not None
            }),
        )

        graph_signal = self._graph_signal_for(query_ids)
        weight = self.graph_weight

        augmented: list[
            tuple[int, object, float, float]
        ] = []
        for index, (item, baseline) in enumerate(ranked):
            interaction_concepts = _extract_concepts(item)
            signal = _aggregate_signal(
                graph_signal,
                interaction_concepts,
            )
            new_score = float(baseline) + weight * signal
            augmented.append((index, item, new_score, signal))

        augmented.sort(
            key=lambda item: (
                -item[2],
                item[0],
            ),
        )

        return [
            (item, score)
            for _, item, score, _ in augmented
        ]

    def rerank_with_breakdown(
        self,
        ranked: Sequence[
            tuple[object, float],
        ],
        query_concept_ids: Iterable[str],
    ) -> list[
        tuple[object, float, float]
    ]:
        """Like :meth:`rerank`, but also returns the graph signal per item.

        Useful for debugging and trace generation.  The third tuple
        element is the raw (unweighted) graph signal; the second is
        the augmented score (baseline + ``graph_weight * signal``).
        """
        query_ids = tuple(
            sorted({
                str(value)
                for value in query_concept_ids
                if value is not None
            }),
        )

        graph_signal = self._graph_signal_for(query_ids)
        weight = self.graph_weight

        augmented: list[
            tuple[int, object, float, float]
        ] = []
        for index, (item, baseline) in enumerate(ranked):
            interaction_concepts = _extract_concepts(item)
            signal = _aggregate_signal(
                graph_signal,
                interaction_concepts,
            )
            new_score = float(baseline) + weight * signal
            augmented.append((index, item, new_score, signal))

        augmented.sort(
            key=lambda item: (
                -item[2],
                item[0],
            ),
        )

        return [
            (item, score, signal)
            for _, item, score, signal in augmented
        ]

    def explain(
        self,
        query_concept_ids: Iterable[str],
    ) -> dict[str, float]:
        """Return the per-concept expansion scores for diagnostics.

        The returned mapping is ``{concept_id: accumulated_score}``.
        It does **not** depend on a particular interaction; callers
        can compose it with their own aggregation policy.
        """
        query_ids = tuple(
            sorted({
                str(value)
                for value in query_concept_ids
                if value is not None
            }),
        )
        return dict(self._graph_signal_for(query_ids))

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _graph_signal_for(
        self,
        query_ids: tuple[str, ...],
    ) -> dict[str, float]:
        """Expand the concept ids through the graph, with caching.

        Returns an empty dict when:
        - the repository is ``None``;
        - the query set is empty;
        - ``graph_weight == 0`` (no point spending the work).
        """
        if self.repository is None:
            return {}
        if not query_ids:
            return {}
        if self.graph_weight <= 0.0:
            return {}

        cached = self._expansion_cache.get(query_ids)
        if cached is not None:
            return cached

        graph = self.repository.get_graph()
        expansion = graph.related_concepts(
            query_ids,
            depth=self.depth,
            include_prerequisite=self.include_prerequisite,
            include_parent=self.include_parent,
            include_related=self.include_related,
            include_similar=self.include_similar,
            weight_floor=self.weight_floor,
            decay=self.decay,
        )

        # Drop the seed ids: they are not "graph signal", they are the
        # input.  ``related_concepts`` returns them with score 0.0
        # anyway, but removing them keeps the contract explicit.
        expansion = {
            key: value
            for key, value in expansion.items()
            if key not in query_ids
        }

        self._expansion_cache[query_ids] = expansion
        return expansion


# ----------------------------------------------------------------------
# Free helpers (kept module-level so tests can call them directly)
# ----------------------------------------------------------------------


def _extract_concepts(item: object) -> list[str]:
    """Best-effort extraction of concept ids from an interaction-like.

    Accepts anything that exposes ``concept_ids`` (a Pydantic model
    attribute, a dataclass field, or a dict key).  Returns ``[]``
    when nothing matches — the ranker should never crash on a
    foreign item because callers may pass pre-validated candidates.
    """
    if item is None:
        return []

    raw = getattr(item, "concept_ids", None)
    if raw is None and isinstance(item, Mapping):
        raw = item.get("concept_ids")
    if raw is None:
        return []

    if isinstance(raw, str):
        return [item.strip() for item in raw.split(",") if item.strip()]

    try:
        return [
            str(value)
            for value in raw
            if value is not None
        ]
    except TypeError:
        return []


def _aggregate_signal(
    expansion: Mapping[str, float],
    interaction_concepts: Iterable[str],
) -> float:
    """Sum expansion scores for the concepts present in the item.

    The aggregate is intentionally a plain sum: it is monotonic in
    the number of overlapping concepts and in the expansion weight,
    so a stronger graph signal always wins over a weaker one in
    ranking.  Callers that need a normalised score (e.g. divide by
    the number of concepts) should compute it themselves.
    """
    if not expansion or not interaction_concepts:
        return 0.0

    total = 0.0
    for concept_id in interaction_concepts:
        contribution = expansion.get(concept_id)
        if contribution is None:
            continue
        total += float(contribution)
    return total


__all__ = [
    "ConceptGraphEvidenceRanker",
]