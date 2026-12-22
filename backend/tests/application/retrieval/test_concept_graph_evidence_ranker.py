"""Tests for :class:`ConceptGraphEvidenceRanker`.

These tests verify the contract that downstream code will rely on:

- ``graph_weight=0.0`` (default) preserves the baseline ranking.
- ``graph_weight > 0`` adds a bonus from the concept graph; the
  ordering still respects the baseline on equal signals.
- The ranker never crashes on missing data (no repository, empty
  graph, foreign item types, empty query).
- The cache is invalidatable so callers can swap graphs at runtime.
"""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from backend.application.retrieval.concept_graph_evidence_ranker import (
    ConceptGraphEvidenceRanker,
)
from backend.domain.knowledge.concept import Concept
from backend.domain.knowledge.concept_graph import ConceptGraph
from backend.domain.knowledge.concept_graph_repository import (
    InMemoryConceptGraphRepository,
)
from backend.domain.knowledge.concept_relationship import (
    ConceptRelationship,
    RelationshipType,
)


# ----------------------------------------------------------------------
# Test doubles
# ----------------------------------------------------------------------


@dataclass
class _InteractionLike:
    """Lightweight stand-in for ``LearningInteraction``.

    The ranker must work with anything that exposes ``concept_ids``
    — including Pydantic models, dataclasses, and dicts — so a
    dataclass is the cheapest way to exercise that.
    """

    label: str
    concept_ids: list[str]


def _rel(
    source: str,
    target: str,
    type_: RelationshipType = RelationshipType.PREREQUISITE,
    weight: float = 1.0,
) -> ConceptRelationship:
    return ConceptRelationship(
        source_id=source,
        target_id=target,
        type=type_,
        weight=weight,
    )


@pytest.fixture()
def chain_graph() -> ConceptGraph:
    """a -> b -> c -> d, plus a disconnected 'e'."""
    return ConceptGraph(
        nodes=tuple(
            Concept(concept_id=x, name=x)
            for x in ("a", "b", "c", "d", "e")
        ),
        relationships=(
            _rel("a", "b", weight=1.0),
            _rel("b", "c", weight=1.0),
            _rel("c", "d", weight=1.0),
        ),
    )


@pytest.fixture()
def repo(chain_graph: ConceptGraph) -> InMemoryConceptGraphRepository:
    return InMemoryConceptGraphRepository(chain_graph)


# ----------------------------------------------------------------------
# Default / pass-through behaviour
# ----------------------------------------------------------------------


class TestPassThrough:
    def test_zero_weight_preserves_baseline_order(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=0.0,
        )
        ranked = [
            (_InteractionLike("x", ["x"]), 0.1),
            (_InteractionLike("y", ["y"]), 0.5),
            (_InteractionLike("z", ["z"]), 0.3),
        ]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        labels = [item.label for item, _ in out]
        # Same as baseline ordering.
        assert labels == ["y", "z", "x"]

    def test_zero_weight_preserves_scores(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=0.0,
        )
        ranked = [
            (_InteractionLike("x", ["a"]), 0.7),  # 'a' is the query
            (_InteractionLike("y", ["b"]), 0.4),
        ]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        # Graph signal at zero weight must not change baseline scores.
        for (item, baseline), (item_out, new_score) in zip(
            ranked, out, strict=False,
        ):
            assert item_out is item
            assert new_score == baseline

    def test_no_repository_preserves_baseline(
        self,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=None,
            graph_weight=1.0,  # even with positive weight
        )
        ranked = [
            (_InteractionLike("x", ["b"]), 0.3),
            (_InteractionLike("y", ["a"]), 0.7),
        ]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        labels = [item.label for item, _ in out]
        assert labels == ["y", "x"]


# ----------------------------------------------------------------------
# Graph signal behaviour
# ----------------------------------------------------------------------


class TestGraphSignal:
    def test_close_concepts_win_when_weight_positive(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
            depth=2,
            decay=0.5,
        )
        ranked = [
            (_InteractionLike("d", ["d"]), 0.5),
            (_InteractionLike("c", ["c"]), 0.5),
            (_InteractionLike("b", ["b"]), 0.5),
            (_InteractionLike("e", ["e"]), 0.5),  # disconnected
        ]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        labels = [item.label for item, _ in out]
        # b (depth 1) > c (depth 2) > d (depth 3, beyond depth=2) == e
        assert labels[0] == "b"
        assert labels[1] == "c"
        assert labels[2:4] == ["d", "e"]

    def test_baseline_wins_on_equal_signals(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=0.01,
            depth=2,
            decay=0.5,
        )
        ranked = [
            (_InteractionLike("d", ["d"]), 0.9),  # beyond depth 2
            (_InteractionLike("c", ["c"]), 0.5),  # depth 2
        ]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        labels = [item.label for item, _ in out]
        # d has higher baseline but no graph signal; c has signal 0.25.
        # 0.9 + 0 vs 0.5 + 0.0025 -> d still wins.
        assert labels == ["d", "c"]

    def test_breakdown_returns_signal(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=0.5,
            depth=2,
            decay=0.5,
        )
        ranked = [
            (_InteractionLike("b", ["b"]), 1.0),
            (_InteractionLike("d", ["d"]), 1.0),
        ]
        out = ranker.rerank_with_breakdown(
            ranked,
            query_concept_ids=["a"],
        )
        # 'b' has signal 0.5 (depth 1, decay=0.5 -> 0.5)
        # 'd' has signal 0.0 (beyond depth=2)
        signals = {
            item.label: signal
            for item, _, signal in out
        }
        assert signals["b"] == pytest.approx(0.5)
        assert signals["d"] == 0.0

    def test_explain_returns_expansion(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
            depth=2,
            decay=0.5,
        )
        expansion = ranker.explain(["a"])
        # 'a' is the seed and must be excluded.
        assert "a" not in expansion
        # 'b' is depth 1, 'c' is depth 2.
        assert "b" in expansion
        assert "c" in expansion
        # Closer concepts have higher expansion scores.
        assert expansion["b"] > expansion["c"]
        # 'd' (depth 3) and 'e' (disconnected) are out of bounds.
        assert "d" not in expansion
        assert "e" not in expansion

    def test_empty_query_yields_no_signal(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
        )
        ranked = [
            (_InteractionLike("x", ["b"]), 0.5),
        ]
        out = ranker.rerank(ranked, query_concept_ids=[])
        assert out[0][1] == 0.5  # unchanged

    def test_skip_expansion_when_weight_zero(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=0.0,
        )
        # explain() must not even bother traversing the graph.
        assert ranker.explain(["a"]) == {}


# ----------------------------------------------------------------------
# Edge type toggles
# ----------------------------------------------------------------------


class TestEdgeTypeToggles:
    def test_disable_related(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        # With only prereq edges the expansion stays prereq-driven.
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
            depth=2,
            decay=0.5,
            include_related=False,
            include_similar=False,
        )
        ranked = [
            (_InteractionLike("b", ["b"]), 0.0),
        ]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        # 'b' is a direct prereq neighbour, score > 0.
        assert out[0][1] > 0.0

    def test_only_prereq_edges(
        self,
        chain_graph: ConceptGraph,
    ) -> None:
        # Build a graph where 'a' only has a 'related' edge to 'b'.
        graph = ConceptGraph(
            nodes=(
                Concept(concept_id="a", name="A"),
                Concept(concept_id="b", name="B"),
            ),
            relationships=(
                ConceptRelationship(
                    source_id="a",
                    target_id="b",
                    type=RelationshipType.RELATED,
                    weight=1.0,
                ),
            ),
        )
        repo = InMemoryConceptGraphRepository(graph)
        only_prereq = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
            depth=2,
            include_related=False,
            include_similar=False,
            include_parent=False,
            include_prerequisite=True,
        )
        # With prereq-only edges and no prereq edges in the graph,
        # expansion of 'a' returns nothing.
        assert only_prereq.explain(["a"]) == {}


# ----------------------------------------------------------------------
# Foreign item types
# ----------------------------------------------------------------------


class TestForeignItems:
    def test_dict_with_concept_ids(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
            depth=2,
            decay=0.5,
        )
        ranked = [
            ({"concept_ids": ["b"]}, 0.0),
            ({"concept_ids": ["d"]}, 0.0),
        ]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        labels = [item["concept_ids"][0] for item, _ in out]
        assert labels == ["b", "d"]

    def test_object_without_attribute_is_skipped(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
            depth=2,
            decay=0.5,
        )

        class _Foreign:
            pass

        ranked = [
            (_Foreign(), 0.5),
        ]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        # No concept ids → no signal → score unchanged.
        assert out[0][1] == 0.5

    def test_none_item_is_handled(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
        )
        ranked = [(None, 0.5)]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        assert out[0][1] == 0.5


# ----------------------------------------------------------------------
# Cache invalidation
# ----------------------------------------------------------------------


class TestCache:
    def test_invalidate_after_graph_swap(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
            depth=2,
            decay=0.5,
        )
        first = ranker.explain(["a"])
        assert first != {}

        # Swap the graph for one without 'a'.
        new_graph = ConceptGraph(
            nodes=(
                Concept(concept_id="x", name="X"),
                Concept(concept_id="y", name="Y"),
            ),
            relationships=(
                ConceptRelationship(
                    source_id="x",
                    target_id="y",
                    type=RelationshipType.PREREQUISITE,
                    weight=1.0,
                ),
            ),
        )
        repo.set_graph(new_graph)

        # Without invalidation, the cache still serves the old graph.
        cached = ranker.explain(["a"])
        assert cached == first

        ranker.invalidate_cache()
        fresh = ranker.explain(["a"])
        # 'a' is not in the new graph so expansion is empty.
        assert fresh == {}

    def test_query_normalisation(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
            depth=2,
            decay=0.5,
        )
        a = ranker.explain(["a"])
        b = ranker.explain(["a", "a"])  # duplicate
        c = ranker.explain({"a"})  # set
        assert a == b == c


# ----------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------


class TestValidation:
    def test_negative_weight_rejected(self) -> None:
        with pytest.raises(ValueError):
            ConceptGraphEvidenceRanker(
                repository=None,
                graph_weight=-1.0,
            )

    def test_negative_depth_rejected(self) -> None:
        with pytest.raises(ValueError):
            ConceptGraphEvidenceRanker(
                repository=None,
                depth=-1,
            )

    def test_zero_decay_rejected(self) -> None:
        with pytest.raises(ValueError):
            ConceptGraphEvidenceRanker(
                repository=None,
                decay=0.0,
            )

    def test_decay_above_one_rejected(self) -> None:
        with pytest.raises(ValueError):
            ConceptGraphEvidenceRanker(
                repository=None,
                decay=1.5,
            )


# ----------------------------------------------------------------------
# Tie-breaking determinism
# ----------------------------------------------------------------------


class TestDeterminism:
    def test_ties_broken_by_input_order(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=1.0,
            depth=2,
            decay=0.5,
        )
        # 'd' (no signal) and 'e' (no signal) tie at the baseline.
        ranked = [
            (_InteractionLike("d", ["d"]), 0.5),
            (_InteractionLike("e", ["e"]), 0.5),
        ]
        out = ranker.rerank(ranked, query_concept_ids=["a"])
        # Input order is preserved on ties.
        labels = [item.label for item, _ in out]
        assert labels == ["d", "e"]

    def test_same_query_yields_same_result(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        ranker = ConceptGraphEvidenceRanker(
            repository=repo,
            graph_weight=0.3,
            depth=2,
            decay=0.5,
        )
        ranked = [
            (_InteractionLike("b", ["b"]), 0.4),
            (_InteractionLike("c", ["c"]), 0.5),
            (_InteractionLike("e", ["e"]), 0.6),
        ]
        out1 = ranker.rerank(ranked, query_concept_ids=["a"])
        out2 = ranker.rerank(ranked, query_concept_ids=["a"])
        assert out1 == out2