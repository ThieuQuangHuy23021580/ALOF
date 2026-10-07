"""Tests for :class:`ConceptGraphDiagnoser`.

The diagnoser must:
- be a no-op when the graph repository is missing or empty;
- surface shared prerequisites of weak concepts;
- cluster weak concepts by common prerequisite;
- blend the mastery gap with a PageRank signal in the structural
  attention score.
"""
from __future__ import annotations

import pytest

from backend.application.retrieval.concept_graph_diagnoser import (
    ConceptGraphDiagnoser,
    ConceptGraphDiagnosis,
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
from backend.domain.learning.knowledge_diagnosis import (
    ConceptDiagnosis,
    KnowledgeDiagnosis,
)


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------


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


def _diag(
    mastery: float,
    attempts: int = 1,
) -> ConceptDiagnosis:
    return ConceptDiagnosis(
        concept_id="x",  # overwritten by caller
        mastery=mastery,
        attempts=attempts,
        has_relevant_evidence=True,
    )


@pytest.fixture()
def cluster_graph() -> ConceptGraph:
    """foundations, arithmetic are shared prerequisites of a and b;
    c depends on b; d and e are isolated."""
    return ConceptGraph(
        nodes=tuple(
            Concept(concept_id=cid, name=cid)
            for cid in (
                "foundations",
                "arithmetic",
                "a",
                "b",
                "c",
                "d",
                "e",
            )
        ),
        relationships=(
            _rel("foundations", "a"),
            _rel("arithmetic", "a"),
            _rel("foundations", "b"),
            _rel("arithmetic", "b"),
            _rel("b", "c"),
        ),
    )


@pytest.fixture()
def repo(cluster_graph: ConceptGraph) -> InMemoryConceptGraphRepository:
    return InMemoryConceptGraphRepository(cluster_graph)


def _build_diagnosis(
    weak: list[str],
    mastery_map: dict[str, float] | None = None,
) -> KnowledgeDiagnosis:
    mastery_map = mastery_map or {}
    concepts: dict[str, ConceptDiagnosis] = {}
    for cid in ("a", "b", "c", "d", "e"):
        concepts[cid] = ConceptDiagnosis(
            concept_id=cid,
            mastery=mastery_map.get(cid, 0.5),
            attempts=2,
            has_relevant_evidence=True,
        )
    return KnowledgeDiagnosis(
        learner_id="l1",
        concepts=concepts,
        weak_concepts=list(weak),
    )


# ----------------------------------------------------------------------
# Pass-through behaviour
# ----------------------------------------------------------------------


class TestPassThrough:
    def test_no_repository_returns_inactive(self) -> None:
        diag = ConceptGraphDiagnoser(repository=None)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a"]),
        )
        assert isinstance(result, ConceptGraphDiagnosis)
        assert result.weak_prerequisites == []
        assert result.transfer_clusters == []
        assert result.structural_attention == {}
        assert result.metadata["concept_graph_activated"] is False
        assert result.metadata["reason"] == "no_repository"

    def test_empty_graph_returns_inactive(
        self,
    ) -> None:
        empty_repo = InMemoryConceptGraphRepository()
        diag = ConceptGraphDiagnoser(repository=empty_repo)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a"]),
        )
        assert result.metadata["concept_graph_activated"] is False
        assert result.metadata["reason"] == "empty_graph"


# ----------------------------------------------------------------------
# Prerequisite hints
# ----------------------------------------------------------------------


class TestPrerequisiteHints:
    def test_shared_prereqs_surfaced(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(repository=repo)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a", "b"]),
        )
        hint_ids = {h.concept_id for h in result.weak_prerequisites}
        assert "foundations" in hint_ids
        assert "arithmetic" in hint_ids

    def test_hint_cluster_size_matches_dependent_count(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(repository=repo)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a", "b"]),
        )
        for hint in result.weak_prerequisites:
            assert hint.cluster_size == len(hint.dependent_concepts)

    def test_hints_sorted_by_cluster_then_id(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(repository=repo)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a", "b"]),
        )
        scores = [h.structural_score for h in result.weak_prerequisites]
        assert scores == sorted(scores, reverse=True)

    def test_max_neighbours_caps_output(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(
            repository=repo,
            max_neighbours=1,
        )
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a", "b"]),
        )
        assert len(result.weak_prerequisites) <= 1

    def test_zero_max_neighbours_returns_empty(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(
            repository=repo,
            max_neighbours=0,
        )
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a", "b"]),
        )
        assert result.weak_prerequisites == []

    def test_diagnoser_concepts_excluded_from_hints(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        # 'b' is a prerequisite of 'c' but also a diagnosed concept.
        # The diagnoser should not return it as a "new" prerequisite
        # because the learner has already seen it.
        diag = ConceptGraphDiagnoser(repository=repo)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["c"]),
        )
        hint_ids = {h.concept_id for h in result.weak_prerequisites}
        # b is a prerequisite of c, but b is in the diagnosis universe.
        assert "b" not in hint_ids


# ----------------------------------------------------------------------
# Transfer clusters
# ----------------------------------------------------------------------


class TestTransferClusters:
    def test_shared_prereq_forms_cluster(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(repository=repo)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a", "b"]),
        )
        cluster_sets = [set(c) for c in result.transfer_clusters]
        # 'a' and 'b' share both foundations and arithmetic.
        assert {"a", "b"} in cluster_sets

    def test_singletons_dropped(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        # c depends on b.  If only c is weak, the cluster is a
        # singleton and must be dropped.
        diag = ConceptGraphDiagnoser(repository=repo)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["c"]),
        )
        # All clusters are of size > 1, so result is empty.
        assert all(len(c) > 1 for c in result.transfer_clusters)

    def test_no_weak_concepts_no_clusters(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(repository=repo)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=[]),
        )
        assert result.transfer_clusters == []


# ----------------------------------------------------------------------
# Structural attention
# ----------------------------------------------------------------------


class TestStructuralAttention:
    def test_attention_blends_mastery_gap_and_pagerank(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(
            repository=repo,
            pagerank_weight=0.5,
        )
        result = diag.augment_diagnosis(
            _build_diagnosis(
                weak=["a", "b", "c"],
                mastery_map={"a": 0.2, "b": 0.5, "c": 0.9},
            ),
        )
        # a (gap=0.8) should score highest; c (gap=0.1) lowest.
        scores = result.structural_attention
        assert scores["a"] > scores["b"] > scores["c"]
        # All in [0, 1].
        for value in scores.values():
            assert 0.0 <= value <= 1.0

    def test_pagerank_weight_zero_collapses_to_gap(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(
            repository=repo,
            pagerank_weight=0.0,
        )
        result = diag.augment_diagnosis(
            _build_diagnosis(
                weak=["a"],
                mastery_map={"a": 0.3, "b": 0.6},
            ),
        )
        # a: gap=0.7; b: gap=0.4
        assert result.structural_attention["a"] == pytest.approx(0.7)
        assert result.structural_attention["b"] == pytest.approx(0.4)

    def test_pagerank_weight_one_collapses_to_pagerank(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(
            repository=repo,
            pagerank_weight=1.0,
        )
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a", "b", "c"]),
        )
        # With weight 1, the score is fully determined by PageRank.
        # All values are normalised to [0, 1] with the highest
        # getting 1.0.
        scores = result.structural_attention
        assert max(scores.values()) == pytest.approx(1.0)


# ----------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------


class TestValidation:
    def test_negative_pagerank_weight_rejected(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        with pytest.raises(ValueError):
            ConceptGraphDiagnoser(
                repository=repo,
                pagerank_weight=-0.1,
            )

    def test_oversized_pagerank_weight_rejected(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        with pytest.raises(ValueError):
            ConceptGraphDiagnoser(
                repository=repo,
                pagerank_weight=1.1,
            )

    def test_negative_max_neighbours_rejected(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        with pytest.raises(ValueError):
            ConceptGraphDiagnoser(
                repository=repo,
                max_neighbours=-1,
            )


# ----------------------------------------------------------------------
# Metadata
# ----------------------------------------------------------------------


class TestMetadata:
    def test_metadata_carries_counters(
        self,
        repo: InMemoryConceptGraphRepository,
    ) -> None:
        diag = ConceptGraphDiagnoser(repository=repo)
        result = diag.augment_diagnosis(
            _build_diagnosis(weak=["a", "b"]),
        )
        assert result.metadata["concept_graph_activated"] is True
        assert result.metadata["prerequisite_hint_count"] >= 1
        assert result.metadata["cluster_count"] >= 1
        assert result.metadata["weak_concept_count"] == 2
        assert result.metadata["pagerank_weight"] == 0.5