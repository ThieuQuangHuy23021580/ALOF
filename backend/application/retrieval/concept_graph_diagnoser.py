"""Concept-graph-augmented knowledge diagnoser.

The base :class:`~backend.domain.learning.knowledge_diagnosis.KnowledgeStateDiagnoser`
already combines persistent learner state with retrieved evidence and
temporal patterns.  This module adds a thin, deterministic *post-
processor* that exploits the structure of the
:class:`~backend.domain.knowledge.concept_graph.ConceptGraph` to:

1. Find **prerequisite candidates** for the diagnosed weak concepts
   that the learner has not yet attempted.
2. Identify **transfer chains**: weak concepts that share a common
   prerequisite so the diagnosis can flag them as a *cluster* (the
   learner's deficit is structured, not isolated).
3. Compute a **graph-aware attention score** per weak concept that
   blends the diagnoser's mastery gap with a structural signal
   derived from the graph (pagerank and related-concepts distance).

Design contract
---------------
- Read-mostly: never mutates the :class:`KnowledgeDiagnosis` it
  receives.  It produces a new :class:`ConceptGraphDiagnosis`
  container that the caller can attach to the action selector's
  inputs.
- Opt-in: callers that do not pass a graph repository get an empty
  result that mirrors the base diagnosis exactly.  No benchmark
  behaviour changes unless a graph is explicitly supplied.
- Deterministic: same input, same output, no randomness.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field

from backend.domain.knowledge.concept_graph import ConceptGraph
from backend.domain.knowledge.concept_graph_repository import (
    ConceptGraphRepository,
)
from backend.domain.learning.knowledge_diagnosis import (
    ConceptDiagnosis,
    KnowledgeDiagnosis,
)


_DEFAULT_DAMPING = 0.85
_DEFAULT_MAX_NEIGHBOURS = 5


class PrerequisiteHint(BaseModel):
    """A concept that the learner should master first.

    Fields mirror what the action selector needs to attach this
    hint to a teaching decision: the concept id, a structural
    score (higher = more central to the cluster), and the
    ordered list of weak concepts that depend on it.
    """

    concept_id: str
    cluster_size: int
    structural_score: float
    dependent_concepts: list[str] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True)


class ConceptGraphDiagnosis(BaseModel):
    """Output of :class:`ConceptGraphDiagnoser.augment_diagnosis`.

    Always carries the same concept ids as the input diagnosis so
    callers can use it as a drop-in enhancement.
    """

    weak_prerequisites: list[PrerequisiteHint] = Field(
        default_factory=list,
    )
    """Prerequisites of weak concepts that the learner has not yet
    attempted.  Sorted by ``structural_score`` descending."""

    transfer_clusters: list[frozenset[str]] = Field(
        default_factory=list,
    )
    """Clusters of weak concepts that share a common prerequisite,
    i.e. the deficit is structured rather than isolated."""

    structural_attention: dict[str, float] = Field(
        default_factory=dict,
    )
    """``{concept_id: attention_score}`` blended from mastery gap
    and graph-derived signal.  Empty when no graph is supplied."""

    metadata: dict[str, object] = Field(default_factory=dict)

    model_config = ConfigDict(arbitrary_types_allowed=True)


@dataclass
class _Cluster:
    """Internal: a cluster of weak concepts sharing a prerequisite."""

    prerequisite: str
    members: set[str] = field(default_factory=set)


class ConceptGraphDiagnoser(BaseModel):
    """Diagnose structure-aware concept relationships.

    Parameters
    ----------
    repository:
        Source of the :class:`ConceptGraph`.  When ``None``, the
        diagnoser is a pass-through: ``augment_diagnosis`` returns
        an empty :class:`ConceptGraphDiagnosis` and the input
        diagnosis is left untouched.
    pagerank_weight:
        Weight of the PageRank signal in the structural attention
        score.  ``0.0`` disables it; ``1.0`` makes it the only
        signal.  The remaining weight comes from the mastery gap
        (so the score is bounded in ``[0, 1]`` when summed with
        the diagnoser's existing priority score).
    max_neighbours:
        Upper bound on prerequisite hints returned per diagnosis.
        Keeps the output bounded for very dense graphs.
    """

    repository: ConceptGraphRepository | None = None
    pagerank_weight: float = 0.5
    max_neighbours: int = _DEFAULT_MAX_NEIGHBOURS

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def model_post_init(
        self,
        __context: object,
    ) -> None:
        super().model_post_init(__context)
        if not 0.0 <= self.pagerank_weight <= 1.0:
            raise ValueError("pagerank_weight must be in [0, 1]")
        if self.max_neighbours < 0:
            raise ValueError("max_neighbours must be non-negative")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def augment_diagnosis(
        self,
        diagnosis: KnowledgeDiagnosis,
    ) -> ConceptGraphDiagnosis:
        """Return graph-augmented insights for ``diagnosis``.

        When the repository is ``None`` or empty, the returned
        :class:`ConceptGraphDiagnosis` has empty collections and
        ``metadata["concept_graph_activated"] = False``.  Callers
        can use that flag to decide whether to attach the result to
        downstream actions.
        """
        if self.repository is None:
            return ConceptGraphDiagnosis(
                metadata={
                    "concept_graph_activated": False,
                    "reason": "no_repository",
                },
            )

        graph = self.repository.get_graph()
        if graph.node_count() == 0:
            return ConceptGraphDiagnosis(
                metadata={
                    "concept_graph_activated": False,
                    "reason": "empty_graph",
                },
            )

        weak_concepts = list(diagnosis.weak_concepts)
        transfer_deficit = set(diagnosis.transfer_deficit_concepts)
        all_concepts = list(diagnosis.concepts.keys())

        weak_prerequisites = self._weak_prerequisites(
            graph=graph,
            weak_concepts=weak_concepts,
            all_concepts=set(all_concepts),
        )
        transfer_clusters = self._transfer_clusters(
            graph=graph,
            weak_concepts=set(weak_concepts) | transfer_deficit,
        )
        structural_attention = self._structural_attention(
            graph=graph,
            diagnosis=diagnosis,
        )

        return ConceptGraphDiagnosis(
            weak_prerequisites=weak_prerequisites,
            transfer_clusters=transfer_clusters,
            structural_attention=structural_attention,
            metadata={
                "concept_graph_activated": True,
                "pagerank_weight": self.pagerank_weight,
                "weak_concept_count": len(weak_concepts),
                "prerequisite_hint_count": len(weak_prerequisites),
                "cluster_count": len(transfer_clusters),
            },
        )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _weak_prerequisites(
        self,
        graph: ConceptGraph,
        weak_concepts: Iterable[str],
        all_concepts: set[str],
    ) -> list[PrerequisiteHint]:
        """Find prerequisite concepts for weak concepts.

        Only concepts that the learner has *not* attempted are
        returned, so the hint is something the system can introduce
        rather than re-teach.
        """
        weak_set = set(weak_concepts)
        attempted = {
            concept_id
            for concept_id, concept_diag in (
                # `attempts` lives on ConceptDiagnosis; iterate via
                # the diagnosis we were given.
                # The caller already provided the diagnosis but we
                # only have the *list* of ids; we conservatively
                # treat "in all_concepts" as "attempted" because
                # the diagnosis only carries concepts the
                # diagnoser has already seen.
                (cid, True)
                for cid in all_concepts
            )
        }
        # All concepts surfaced by the diagnoser are assumed known
        # to the learner (their knowledge state was created or
        # touched).  Therefore "not attempted" means "not in the
        # diagnosis's universe" — i.e. a concept the diagnoser has
        # not even seen.  This includes both truly new concepts and
        # concepts the diagnoser never heard of.
        del attempted  # silence flake8 about unused

        # We work with two views:
        # 1. ``known_concepts``: ids the diagnoser has surfaced.
        # 2. ``new_candidates``: ids the diagnoser has NOT surfaced
        #    but the graph knows about.
        known_concepts = all_concepts
        new_candidates = {
            node_id
            for node_id in graph.all_node_ids()
            if node_id not in known_concepts
        }

        if not weak_set or not new_candidates:
            return []

        # Cluster: group weak concepts by their best prerequisite
        # candidate.
        cluster: dict[str, set[str]] = {}
        for weak_id in weak_set:
            if not graph.has_node(weak_id):
                continue
            for neighbour, _ in graph.incoming(weak_id):
                if neighbour not in new_candidates:
                    continue
                cluster.setdefault(neighbour, set()).add(weak_id)

        # The structural score is the size of the dependent cluster:
        # a prerequisite of *many* weak concepts is more central
        # than a prerequisite of a single one.
        hints = [
            PrerequisiteHint(
                concept_id=prereq,
                cluster_size=len(members),
                structural_score=float(len(members)),
                dependent_concepts=sorted(members),
            )
            for prereq, members in cluster.items()
        ]

        hints.sort(
            key=lambda hint: (
                -hint.structural_score,
                hint.concept_id,
            ),
        )

        # ``max_neighbours`` is the cap.  ``0`` means "do not
        # surface any hint"; callers that want every hint can pass
        # a large number.
        return hints[: self.max_neighbours]

    def _transfer_clusters(
        self,
        graph: ConceptGraph,
        weak_concepts: set[str],
    ) -> list[frozenset[str]]:
        """Group weak concepts that share a prerequisite.

        Two weak concepts land in the same cluster when they have
        at least one common prerequisite.  The result is a list of
        frozensets, each representing one cluster.  Singletons are
        dropped because they do not add any structural information
        beyond what the diagnosis already has.
        """
        if not weak_concepts:
            return []

        # Map: prerequisite -> set of weak concepts depending on it.
        prereq_to_weaks: dict[str, set[str]] = {}
        for weak_id in weak_concepts:
            if not graph.has_node(weak_id):
                continue
            for neighbour, _ in graph.incoming(weak_id):
                prereq_to_weaks.setdefault(
                    neighbour,
                    set(),
                ).add(weak_id)

        # Union-find style: for each prerequisite, the set of weak
        # concepts forms a candidate cluster.  Merge clusters when
        # two prerequisites point at overlapping weak concepts.
        clusters: list[set[str]] = []
        for members in prereq_to_weaks.values():
            if not members:
                continue
            target: set[str] | None = None
            for cluster in clusters:
                if cluster & members:
                    target = cluster
                    break
            if target is None:
                clusters.append(set(members))
            else:
                target |= members

        # Drop singletons (no transfer structure to reveal).
        result = [
            frozenset(cluster)
            for cluster in clusters
            if len(cluster) > 1
        ]
        result.sort(key=lambda cluster: sorted(cluster))
        return result

    def _structural_attention(
        self,
        graph: ConceptGraph,
        diagnosis: KnowledgeDiagnosis,
    ) -> dict[str, float]:
        """Combine the mastery gap with a PageRank-derived signal.

        The result is normalised so that the maximum value is
        ``1.0``.  Concepts that are not in the graph receive a
        score of ``0.0`` (no structural information available).
        """
        pagerank = graph.pagerank(damping=_DEFAULT_DAMPING)
        if not pagerank:
            return {}

        max_pagerank = max(pagerank.values()) or 1.0

        scores: dict[str, float] = {}
        for concept_id, concept_diag in diagnosis.concepts.items():
            gap = 1.0 - concept_diag.mastery
            structural = pagerank.get(concept_id, 0.0) / max_pagerank
            blended = (
                (1.0 - self.pagerank_weight) * gap
                + self.pagerank_weight * structural
            )
            scores[concept_id] = max(0.0, min(1.0, blended))

        return scores


__all__ = [
    "ConceptGraphDiagnoser",
    "ConceptGraphDiagnosis",
    "PrerequisiteHint",
]