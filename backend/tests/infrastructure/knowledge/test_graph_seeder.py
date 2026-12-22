"""Tests for the ALOF concept-graph seeder.

The seeder is the bridge between the existing concept registry
(``alof_benchmark_concept_registry_v1.json``) and the new
:class:`ConceptGraph` model.  Tests verify that:

- in-memory assembly works for all three relationship record types
  (Pydantic model, ``SeedEdgeRecord``, raw dict);
- the seeder is forgiving about missing concepts (it reports them
  but does not raise);
- the seeder is strict about bad JSON / wrong shape;
- the namespaced ``{"relationships": [...]}`` layout is supported.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.domain.knowledge.concept import Concept
from backend.domain.knowledge.concept_graph import ConceptGraph
from backend.domain.knowledge.concept_relationship import (
    ConceptRelationship,
    RelationshipType,
)
from backend.infrastructure.knowledge.graph_seeder import (
    GraphSeedError,
    GraphSeeder,
    SeedEdgeRecord,
    build_concept_graph,
)


# ----------------------------------------------------------------------
# Fixtures
# ----------------------------------------------------------------------


@pytest.fixture()
def concepts() -> tuple[Concept, ...]:
    return tuple(
        Concept(concept_id=cid, name=cid)
        for cid in ("a", "b", "c", "d", "e")
    )


@pytest.fixture()
def seed_file(tmp_path: Path) -> Path:
    path = tmp_path / "relationships.json"
    path.write_text(
        json.dumps([
            {
                "source_id": "a",
                "target_id": "b",
                "type": "prerequisite",
                "weight": 0.7,
            },
            {
                "source_id": "b",
                "target_id": "c",
                "type": "prerequisite",
            },
        ]),
        encoding="utf-8",
    )
    return path


# ----------------------------------------------------------------------
# build_concept_graph
# ----------------------------------------------------------------------


class TestBuildConceptGraph:
    def test_pydantic_relationship_record(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        rels = [
            ConceptRelationship(
                source_id="a",
                target_id="b",
                type=RelationshipType.PREREQUISITE,
            ),
        ]
        graph, report = build_concept_graph(concepts, rels)
        assert graph.edge_count() == 1
        assert report.applied == 1

    def test_seed_edge_record(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        rels = [
            SeedEdgeRecord(
                source_id="a",
                target_id="b",
                type=RelationshipType.PREREQUISITE,
                weight=0.4,
            ),
        ]
        graph, report = build_concept_graph(concepts, rels)
        assert graph.edge_count() == 1
        edge = next(iter(graph._edges_by_key.values()))
        assert edge.weight == pytest.approx(0.4)

    def test_dict_record(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        rels = [
            {
                "source_id": "a",
                "target_id": "b",
                "type": "prerequisite",
            },
        ]
        graph, report = build_concept_graph(concepts, rels)
        assert graph.edge_count() == 1

    def test_mixed_records(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        rels = [
            ConceptRelationship(
                source_id="a",
                target_id="b",
                type=RelationshipType.PREREQUISITE,
            ),
            SeedEdgeRecord(
                source_id="b",
                target_id="c",
                type=RelationshipType.RELATED,
            ),
            {"source_id": "c", "target_id": "d", "type": "prerequisite"},
        ]
        graph, report = build_concept_graph(concepts, rels)
        assert graph.edge_count() == 3
        assert report.applied == 3

    def test_missing_concept_does_not_raise(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        rels = [
            ConceptRelationship(
                source_id="ghost",
                target_id="b",
                type=RelationshipType.PREREQUISITE,
            ),
        ]
        graph, report = build_concept_graph(concepts, rels)
        assert graph.edge_count() == 0
        assert report.skipped_missing_nodes == 1
        assert "ghost" in report.missing_concepts

    def test_zero_weight_dropped(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        rels = [
            ConceptRelationship(
                source_id="a",
                target_id="b",
                type=RelationshipType.PREREQUISITE,
                weight=0.0,
            ),
            ConceptRelationship(
                source_id="a",
                target_id="c",
                type=RelationshipType.PREREQUISITE,
                weight=0.4,
            ),
        ]
        graph, report = build_concept_graph(concepts, rels)
        assert graph.edge_count() == 1
        assert report.skipped_zero_weight == 1

    def test_unsupported_type_raises(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        with pytest.raises(GraphSeedError):
            build_concept_graph(concepts, ["not-a-record"])  # type: ignore[list-item]

    def test_invalid_dict_record_raises(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        with pytest.raises(GraphSeedError):
            build_concept_graph(
                concepts,
                [{"source_id": "a"}],  # missing target_id, type
            )

    def test_extra_fields_ignored(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        rels = [
            {
                "source_id": "a",
                "target_id": "b",
                "type": "prerequisite",
                "extra_field": "ignored",
            },
        ]
        graph, _ = build_concept_graph(concepts, rels)
        assert graph.edge_count() == 1


# ----------------------------------------------------------------------
# GraphSeeder
# ----------------------------------------------------------------------


class TestGraphSeeder:
    def test_loads_bare_list(
        self,
        concepts: tuple[Concept, ...],
        seed_file: Path,
    ) -> None:
        seeder = GraphSeeder(
            relationships_path=seed_file,
            concepts=concepts,
        )
        graph, report = seeder.seed()
        assert graph.edge_count() == 2
        assert report.applied == 2
        assert report.skipped_missing_nodes == 0

    def test_loads_namespaced_payload(
        self,
        concepts: tuple[Concept, ...],
        tmp_path: Path,
    ) -> None:
        path = tmp_path / "ns.json"
        path.write_text(
            json.dumps({
                "relationships": [
                    {
                        "source_id": "a",
                        "target_id": "b",
                        "type": "prerequisite",
                    },
                ],
            }),
            encoding="utf-8",
        )
        seeder = GraphSeeder(
            relationships_path=path,
            concepts=concepts,
        )
        graph, report = seeder.seed()
        assert graph.edge_count() == 1
        assert report.applied == 1

    def test_seed_into_uses_existing_graph(
        self,
        seed_file: Path,
    ) -> None:
        base = ConceptGraph(
            nodes=(
                Concept(concept_id="a", name="A"),
                Concept(concept_id="b", name="B"),
            ),
        )
        seeder = GraphSeeder(relationships_path=seed_file)
        graph, report = seeder.seed_into(base)
        # 'c' must be added because the seed references it.
        assert graph.has_node("c")
        assert report.applied == 2

    def test_missing_file_raises(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        seeder = GraphSeeder(
            relationships_path="does-not-exist.json",
            concepts=concepts,
        )
        with pytest.raises(GraphSeedError, match="not found"):
            seeder.seed()

    def test_invalid_json_raises(
        self, concepts: tuple[Concept, ...], tmp_path: Path,
    ) -> None:
        path = tmp_path / "bad.json"
        path.write_text("{not valid json", encoding="utf-8")
        seeder = GraphSeeder(
            relationships_path=path,
            concepts=concepts,
        )
        with pytest.raises(GraphSeedError, match="invalid JSON"):
            seeder.seed()

    def test_non_list_payload_raises(
        self, concepts: tuple[Concept, ...], tmp_path: Path,
    ) -> None:
        path = tmp_path / "bad.json"
        path.write_text(json.dumps({"oops": 1}), encoding="utf-8")
        seeder = GraphSeeder(
            relationships_path=path,
            concepts=concepts,
        )
        with pytest.raises(GraphSeedError, match="list"):
            seeder.seed()

    def test_no_path_returns_empty(
        self, concepts: tuple[Concept, ...],
    ) -> None:
        seeder = GraphSeeder(concepts=concepts)
        graph, report = seeder.seed()
        assert graph.edge_count() == 0
        assert report.applied == 0


# ----------------------------------------------------------------------
# Integration with the registry
# ----------------------------------------------------------------------


class TestRegistryIntegration:
    """End-to-end: load the real ALOF registry and seed a graph.

    The goal is to confirm the pipeline does not choke on the real
    registry file.  Because the registry carries no relationships,
    the resulting graph has zero edges but all 100 nodes.
    """

    REGISTRY_PATH = (
        Path(__file__).resolve().parents[3]
        / "benchmark"
        / "ALOF"
        / "data"
        / "alof_benchmark_concept_registry_v1.json"
    )

    @pytest.mark.skipif(
        not (
            Path(__file__).resolve().parents[3]
            / "benchmark"
            / "ALOF"
            / "data"
            / "alof_benchmark_concept_registry_v1.json"
        ).exists(),
        reason="ALOF registry not present in this checkout",
    )
    def test_loads_real_registry(self) -> None:
        from backend.infrastructure.knowledge.json_concept_repository import (
            JsonConceptRepository,
        )

        repo = JsonConceptRepository(self.REGISTRY_PATH)
        graph, report = build_concept_graph(
            concepts=repo.list(),
            relationships=[],
        )
        # The registry has 100 concepts; no relationships yet.
        assert graph.node_count() == 100
        assert graph.edge_count() == 0
        assert report.applied == 0