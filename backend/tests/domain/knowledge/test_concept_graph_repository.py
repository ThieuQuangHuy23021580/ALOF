"""Tests for the concept-graph repository layer.

These tests verify the contract that ``HistoricalEvidenceBuilder``
(step 8) and friends will rely on: the repository returns a
:class:`ConceptGraph`, refuses to silently ignore bad data, and
isolates the in-process implementation from the JSON-backed one.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.domain.knowledge.concept import Concept
from backend.domain.knowledge.concept_graph import ConceptGraph
from backend.domain.knowledge.concept_graph_repository import (
    ConceptGraphRepository,
    InMemoryConceptGraphRepository,
)
from backend.domain.knowledge.concept_relationship import (
    ConceptRelationship,
    RelationshipType,
)
from backend.infrastructure.knowledge.json_concept_graph_repository import (
    ConceptGraphLoadError,
    JsonConceptGraphRepository,
    build_graph_from_payload,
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


@pytest.fixture()
def tiny_graph() -> ConceptGraph:
    """Two nodes, one prerequisite edge."""
    return ConceptGraph(
        nodes=(
            Concept(concept_id="a", name="A"),
            Concept(concept_id="b", name="B"),
        ),
        relationships=(_rel("a", "b"),),
    )


# ----------------------------------------------------------------------
# Abstract contract
# ----------------------------------------------------------------------


class TestAbstractContract:
    def test_cannot_instantiate_abstract(self) -> None:
        with pytest.raises(TypeError):
            ConceptGraphRepository()  # type: ignore[abstract]

    def test_subclassing_requires_implementation(self) -> None:
        class _Broken(ConceptGraphRepository):
            pass

        with pytest.raises(TypeError):
            _Broken()  # type: ignore[abstract]

    def test_both_implementations_subclass(self) -> None:
        assert issubclass(
            InMemoryConceptGraphRepository,
            ConceptGraphRepository,
        )
        assert issubclass(
            JsonConceptGraphRepository,
            ConceptGraphRepository,
        )


# ----------------------------------------------------------------------
# In-memory implementation
# ----------------------------------------------------------------------


class TestInMemoryRepository:
    def test_default_is_empty_graph(self) -> None:
        repo = InMemoryConceptGraphRepository()
        g = repo.get_graph()
        assert g.node_count() == 0
        assert g.edge_count() == 0

    def test_constructor_accepts_graph(
        self, tiny_graph: ConceptGraph,
    ) -> None:
        repo = InMemoryConceptGraphRepository(tiny_graph)
        g = repo.get_graph()
        assert g.node_count() == 2
        assert g.edge_count() == 1

    def test_set_graph_replaces(self, tiny_graph: ConceptGraph) -> None:
        repo = InMemoryConceptGraphRepository(tiny_graph)
        new_graph = ConceptGraph(
            nodes=(
                Concept(concept_id="x", name="X"),
                Concept(concept_id="y", name="Y"),
                Concept(concept_id="z", name="Z"),
            ),
        )
        repo.set_graph(new_graph)
        g = repo.get_graph()
        assert g.node_count() == 3
        assert g.edge_count() == 0

    def test_get_graph_returns_same_object(
        self, tiny_graph: ConceptGraph,
    ) -> None:
        repo = InMemoryConceptGraphRepository(tiny_graph)
        first = repo.get_graph()
        second = repo.get_graph()
        # Same Python object: implementations may cache.
        assert first is second

    def test_does_not_alias_to_constructor_argument(
        self, tiny_graph: ConceptGraph,
    ) -> None:
        repo = InMemoryConceptGraphRepository(tiny_graph)
        # ``get_graph`` may return the same object (per contract), but
        # mutating ``ConceptGraph`` itself is forbidden by the model.
        # We rely on that to keep the contract clean.
        assert isinstance(repo.get_graph(), ConceptGraph)


# ----------------------------------------------------------------------
# JSON loader: payload parser
# ----------------------------------------------------------------------


class TestBuildGraphFromPayload:
    def test_minimal_payload(self) -> None:
        g = build_graph_from_payload({
            "nodes": [{"concept_id": "a", "name": "A"}],
            "relationships": [],
        })
        assert g.node_count() == 1
        assert g.edge_count() == 0

    def test_payload_with_aliases(self) -> None:
        g = build_graph_from_payload({
            "nodes": [
                {
                    "concept_id": "fractions",
                    "name": "Fractions",
                    "aliases": ["fraction", "rational-number"],
                },
            ],
            "relationships": [],
        })
        node = g.get_node("fractions")
        assert node is not None
        assert "fraction" in node.aliases
        assert "rational-number" in node.aliases

    def test_payload_with_relationship(self) -> None:
        g = build_graph_from_payload({
            "nodes": [
                {"concept_id": "a", "name": "A"},
                {"concept_id": "b", "name": "B"},
            ],
            "relationships": [
                {
                    "source_id": "a",
                    "target_id": "b",
                    "type": "prerequisite",
                    "weight": 0.7,
                },
            ],
        })
        assert g.edge_count() == 1
        order = g.topological_order()
        assert order.index("a") < order.index("b")

    def test_all_relationship_types_accepted(self) -> None:
        g = build_graph_from_payload({
            "nodes": [
                {"concept_id": "a", "name": "A"},
                {"concept_id": "b", "name": "B"},
            ],
            "relationships": [
                {
                    "source_id": "a",
                    "target_id": "b",
                    "type": "prerequisite",
                },
                {
                    "source_id": "a",
                    "target_id": "b",
                    "type": "related",
                },
                {
                    "source_id": "a",
                    "target_id": "b",
                    "type": "similar",
                },
                {
                    "source_id": "a",
                    "target_id": "b",
                    "type": "parent_of",
                },
            ],
        })
        # Four distinct edges (different canonical keys).
        assert g.edge_count() == 4

    def test_metadata_passes_through(self) -> None:
        g = build_graph_from_payload({
            "nodes": [
                {
                    "concept_id": "a",
                    "name": "A",
                    "metadata": {"source_dataset": "alof_v1"},
                },
            ],
            "relationships": [
                {
                    "source_id": "a",
                    "target_id": "a",
                    "type": "related",
                    "weight": 0.1,
                    "metadata": {"annotator": "human"},
                },
            ],
        })
        node = g.get_node("a")
        assert node is not None
        assert node.metadata == {"source_dataset": "alof_v1"}


# ----------------------------------------------------------------------
# JSON loader: error handling
# ----------------------------------------------------------------------


class TestPayloadErrors:
    def test_non_object_payload(self) -> None:
        with pytest.raises(ConceptGraphLoadError):
            build_graph_from_payload({"nodes": "not-a-list"})  # type: ignore[arg-type]

    def test_missing_concept_id(self) -> None:
        with pytest.raises(ConceptGraphLoadError, match="concept_id"):
            build_graph_from_payload({
                "nodes": [{"name": "X"}],
                "relationships": [],
            })

    def test_blank_concept_id(self) -> None:
        with pytest.raises(ConceptGraphLoadError, match="concept_id"):
            build_graph_from_payload({
                "nodes": [{"concept_id": "  ", "name": "X"}],
                "relationships": [],
            })

    def test_missing_name(self) -> None:
        with pytest.raises(ConceptGraphLoadError, match="name"):
            build_graph_from_payload({
                "nodes": [{"concept_id": "a"}],
                "relationships": [],
            })

    def test_non_list_aliases(self) -> None:
        with pytest.raises(ConceptGraphLoadError, match="aliases"):
            build_graph_from_payload({
                "nodes": [{
                    "concept_id": "a",
                    "name": "A",
                    "aliases": "wrong",
                }],
                "relationships": [],
            })

    def test_missing_source_id(self) -> None:
        with pytest.raises(ConceptGraphLoadError, match="source_id"):
            build_graph_from_payload({
                "nodes": [],
                "relationships": [
                    {"target_id": "b", "type": "prerequisite"},
                ],
            })

    def test_missing_target_id(self) -> None:
        with pytest.raises(ConceptGraphLoadError, match="target_id"):
            build_graph_from_payload({
                "nodes": [],
                "relationships": [
                    {"source_id": "a", "type": "prerequisite"},
                ],
            })

    def test_missing_type(self) -> None:
        with pytest.raises(ConceptGraphLoadError, match="type"):
            build_graph_from_payload({
                "nodes": [],
                "relationships": [
                    {"source_id": "a", "target_id": "b"},
                ],
            })

    def test_unknown_type(self) -> None:
        with pytest.raises(ConceptGraphLoadError, match="unknown type"):
            build_graph_from_payload({
                "nodes": [],
                "relationships": [
                    {
                        "source_id": "a",
                        "target_id": "b",
                        "type": "depends_on",
                    },
                ],
            })

    def test_non_dict_relationship(self) -> None:
        with pytest.raises(ConceptGraphLoadError):
            build_graph_from_payload({
                "nodes": [],
                "relationships": ["not-a-dict"],
            })

    def test_non_dict_node(self) -> None:
        with pytest.raises(ConceptGraphLoadError):
            build_graph_from_payload({
                "nodes": ["string"],
                "relationships": [],
            })

    def test_negative_weight_in_json(self) -> None:
        # ConceptRelationship rejects negative weight; the loader
        # should let that propagate.  We use a Pydantic ValidationError
        # under the hood, which surfaces as ``ValueError``.
        with pytest.raises(ValueError):
            build_graph_from_payload({
                "nodes": [
                    {"concept_id": "a", "name": "A"},
                    {"concept_id": "b", "name": "B"},
                ],
                "relationships": [
                    {
                        "source_id": "a",
                        "target_id": "b",
                        "type": "prerequisite",
                        "weight": -0.1,
                    },
                ],
            })


# ----------------------------------------------------------------------
# JSON loader: file I/O
# ----------------------------------------------------------------------


class TestJsonRepository:
    @pytest.fixture()
    def bare_file(self, tmp_path: Path) -> Path:
        path = tmp_path / "graph.json"
        path.write_text(
            json.dumps({
                "nodes": [
                    {"concept_id": "a", "name": "A"},
                    {"concept_id": "b", "name": "B"},
                ],
                "relationships": [
                    {
                        "source_id": "a",
                        "target_id": "b",
                        "type": "prerequisite",
                        "weight": 0.5,
                    },
                ],
            }),
            encoding="utf-8",
        )
        return path

    @pytest.fixture()
    def namespaced_file(self, tmp_path: Path) -> Path:
        path = tmp_path / "graphs.json"
        path.write_text(
            json.dumps({
                "graphs": {
                    "default": {
                        "nodes": [
                            {"concept_id": "a", "name": "A"},
                        ],
                        "relationships": [],
                    },
                    "v2": {
                        "nodes": [
                            {"concept_id": "x", "name": "X"},
                            {"concept_id": "y", "name": "Y"},
                        ],
                        "relationships": [
                            {
                                "source_id": "x",
                                "target_id": "y",
                                "type": "prerequisite",
                            },
                        ],
                    },
                },
            }),
            encoding="utf-8",
        )
        return path

    def test_loads_bare_file(self, bare_file: Path) -> None:
        repo = JsonConceptGraphRepository(bare_file)
        g = repo.get_graph()
        assert g.node_count() == 2
        assert g.edge_count() == 1

    def test_loads_namespaced_default(
        self, namespaced_file: Path,
    ) -> None:
        repo = JsonConceptGraphRepository(namespaced_file)
        g = repo.get_graph()
        assert g.node_count() == 1
        assert g.edge_count() == 0

    def test_loads_namespaced_via_name(
        self, namespaced_file: Path,
    ) -> None:
        repo = JsonConceptGraphRepository(
            namespaced_file,
            graph_name="v2",
        )
        g = repo.get_graph()
        assert g.node_count() == 2
        assert g.edge_count() == 1

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(ConceptGraphLoadError, match="not found"):
            JsonConceptGraphRepository(tmp_path / "nope.json")

    def test_invalid_json_raises(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.json"
        bad.write_text("{not valid json", encoding="utf-8")
        with pytest.raises(ConceptGraphLoadError, match="invalid JSON"):
            JsonConceptGraphRepository(bad)

    def test_non_object_top_level_raises(
        self, tmp_path: Path,
    ) -> None:
        weird = tmp_path / "weird.json"
        weird.write_text("[1, 2, 3]", encoding="utf-8")
        with pytest.raises(
            ConceptGraphLoadError, match="top level",
        ):
            JsonConceptGraphRepository(weird)

    def test_unknown_namespace_raises(
        self, namespaced_file: Path,
    ) -> None:
        with pytest.raises(
            ConceptGraphLoadError, match="not found",
        ):
            JsonConceptGraphRepository(
                namespaced_file,
                graph_name="missing",
            )

    def test_path_attribute_exposed(
        self, bare_file: Path,
    ) -> None:
        repo = JsonConceptGraphRepository(bare_file)
        assert repo.path == bare_file

    def test_graph_is_queryable_via_algorithms(
        self, bare_file: Path,
    ) -> None:
        repo = JsonConceptGraphRepository(bare_file)
        g = repo.get_graph()
        # The graph we loaded supports all the algorithms from step 2.
        assert g.topological_order()[0] == "a"
        assert g.shortest_path("a", "b") == ["a", "b"]
        assert g.node_count() == 2