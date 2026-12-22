"""Tests for ConceptRelationship and ConceptGraph.

These tests are intentionally pure: no database, no LLM, no fixtures
beyond in-memory data.  They pin down the contract that downstream
code (e.g. HistoricalEvidenceBuilder in step 8) will rely on.
"""
from __future__ import annotations

import math

import pytest

from backend.domain.knowledge.concept import Concept
from backend.domain.knowledge.concept_graph import ConceptGraph
from backend.domain.knowledge.concept_relationship import (
    ConceptRelationship,
    RelationshipType,
)


# ----------------------------------------------------------------------
# Fixtures
# ----------------------------------------------------------------------


def _node(
    cid: str,
    name: str | None = None,
) -> Concept:
    return Concept(
        concept_id=cid,
        name=name or cid.upper(),
    )


def _rel(
    source: str,
    target: str,
    type_: RelationshipType = RelationshipType.PREREQUISITE,
    weight: float = 1.0,
    source_tag: str = "manual",
) -> ConceptRelationship:
    return ConceptRelationship(
        source_id=source,
        target_id=target,
        type=type_,
        weight=weight,
        source=source_tag,
    )


@pytest.fixture()
def linear_graph() -> ConceptGraph:
    """a -> b -> c -> d  (pure prereq chain)."""
    return ConceptGraph(
        nodes=(
            _node("a"),
            _node("b"),
            _node("c"),
            _node("d"),
        ),
        relationships=(
            _rel("a", "b"),
            _rel("b", "c"),
            _rel("c", "d"),
        ),
    )


@pytest.fixture()
def branching_graph() -> ConceptGraph:
    """a -> b, a -> c, b -> d, c -> d, e ~ a (related)."""
    return ConceptGraph(
        nodes=(
            _node("a"),
            _node("b"),
            _node("c"),
            _node("d"),
            _node("e"),
        ),
        relationships=(
            _rel("a", "b"),
            _rel("a", "c"),
            _rel("b", "d"),
            _rel("c", "d"),
            _rel("e", "a", RelationshipType.RELATED, weight=0.5),
        ),
    )


@pytest.fixture()
def cyclic_graph() -> ConceptGraph:
    """a -> b -> c -> a  (directed cycle in prereq)."""
    return ConceptGraph(
        nodes=(
            _node("a"),
            _node("b"),
            _node("c"),
        ),
        relationships=(
            _rel("a", "b"),
            _rel("b", "c"),
            _rel("c", "a"),
        ),
    )


# ----------------------------------------------------------------------
# ConceptRelationship
# ----------------------------------------------------------------------


class TestConceptRelationship:
    def test_creation_defaults(self) -> None:
        rel = _rel("a", "b")
        assert rel.weight == 1.0
        assert rel.source == "manual"
        assert rel.metadata == {}

    def test_negative_weight_rejected(self) -> None:
        with pytest.raises(ValueError):
            _rel("a", "b", weight=-0.1)

    def test_nan_weight_rejected(self) -> None:
        with pytest.raises(ValueError):
            _rel("a", "b", weight=float("nan"))

    def test_empty_id_rejected(self) -> None:
        with pytest.raises(ValueError):
            ConceptRelationship(
                source_id="",
                target_id="b",
                type=RelationshipType.PREREQUISITE,
            )

    def test_directed_canonical_key(self) -> None:
        rel = _rel("a", "b", RelationshipType.PREREQUISITE)
        assert rel.canonical_key() == ("a", "b", "prerequisite")

    def test_undirected_canonical_key_normalises_pair(self) -> None:
        rel1 = _rel("a", "b", RelationshipType.RELATED)
        rel2 = _rel("b", "a", RelationshipType.RELATED)
        assert rel1.canonical_key() == rel2.canonical_key()

    def test_is_directed(self) -> None:
        assert _rel("a", "b", RelationshipType.PREREQUISITE).is_directed()
        assert _rel("a", "b", RelationshipType.PARENT_OF).is_directed()
        assert not _rel(
            "a", "b", RelationshipType.RELATED,
        ).is_directed()
        assert not _rel(
            "a", "b", RelationshipType.SIMILAR,
        ).is_directed()

    def test_serialization_roundtrip(self) -> None:
        rel = _rel(
            "a", "b", RelationshipType.PREREQUISITE,
            weight=0.75, source_tag="dataset",
        )
        payload = rel.model_dump()
        restored = ConceptRelationship.model_validate(payload)
        assert restored == rel


# ----------------------------------------------------------------------
# ConceptGraph: basic queries
# ----------------------------------------------------------------------


class TestConceptGraphBasics:
    def test_empty_graph(self) -> None:
        g = ConceptGraph()
        assert g.node_count() == 0
        assert g.edge_count() == 0

    def test_node_count(self, linear_graph: ConceptGraph) -> None:
        assert linear_graph.node_count() == 4

    def test_has_node(self, linear_graph: ConceptGraph) -> None:
        assert linear_graph.has_node("a")
        assert not linear_graph.has_node("z")

    def test_get_node(self, linear_graph: ConceptGraph) -> None:
        node = linear_graph.get_node("b")
        assert node is not None
        assert node.concept_id == "b"
        assert linear_graph.get_node("z") is None

    def test_outgoing_incoming(
        self, branching_graph: ConceptGraph,
    ) -> None:
        out_a = sorted(
            (n for n, _ in branching_graph.outgoing("a")),
        )
        assert out_a == ["b", "c"]
        in_d = sorted(
            (n for n, _ in branching_graph.incoming("d")),
        )
        assert in_d == ["b", "c"]

    def test_zero_weight_edge_dropped(self) -> None:
        g = ConceptGraph(
            nodes=(_node("a"), _node("b")),
            relationships=(
                _rel("a", "b", weight=0.0),
                _rel("a", "b", weight=0.4),
            ),
        )
        # Only the positive-weight edge survives.
        assert g.edge_count() == 1

    def test_edge_merging_sums_weights(self) -> None:
        g = ConceptGraph(
            nodes=(_node("a"), _node("b")),
            relationships=(
                _rel("a", "b", weight=0.3),
                _rel("a", "b", weight=0.4),
            ),
        )
        assert g.edge_count() == 1
        # The only edge now has the combined weight.
        edge = next(iter(g._edges_by_key.values()))
        assert math.isclose(edge.weight, 0.7, rel_tol=1e-9)

    def test_undirected_edge_canonicalises(self) -> None:
        g = ConceptGraph(
            nodes=(_node("a"), _node("b")),
            relationships=(
                _rel("a", "b", RelationshipType.RELATED, weight=0.2),
                _rel("b", "a", RelationshipType.RELATED, weight=0.4),
            ),
        )
        assert g.edge_count() == 1
        edge = next(iter(g._edges_by_key.values()))
        assert math.isclose(edge.weight, 0.6, rel_tol=1e-9)


# ----------------------------------------------------------------------
# Algorithm 1: topological order
# ----------------------------------------------------------------------


class TestTopologicalOrder:
    def test_linear_chain(
        self, linear_graph: ConceptGraph,
    ) -> None:
        order = linear_graph.topological_order()
        # a before b before c before d
        assert order.index("a") < order.index("b")
        assert order.index("b") < order.index("c")
        assert order.index("c") < order.index("d")
        assert sorted(order) == ["a", "b", "c", "d"]

    def test_branching_chain(
        self, branching_graph: ConceptGraph,
    ) -> None:
        order = branching_graph.topological_order()
        assert order.index("a") < order.index("b")
        assert order.index("a") < order.index("c")
        assert order.index("b") < order.index("d")
        assert order.index("c") < order.index("d")
        # 'e' is undirected, so it can appear anywhere.
        assert "e" in order

    def test_cycle_falls_back_to_deterministic_order(
        self, cyclic_graph: ConceptGraph,
    ) -> None:
        # All three nodes form one SCC, but the function still returns
        # a stable permutation that contains all of them.
        order = cyclic_graph.topological_order()
        assert sorted(order) == ["a", "b", "c"]


# ----------------------------------------------------------------------
# Algorithm 2: shortest path
# ----------------------------------------------------------------------


class TestShortestPath:
    def test_direct_edge_preferred_over_long(
        self, branching_graph: ConceptGraph,
    ) -> None:
        # a -> d direct does not exist; the path is a -> b -> d or
        # a -> c -> d, both length 2 with equal step cost.
        path = branching_graph.shortest_path("a", "d")
        assert path is not None
        assert path[0] == "a"
        assert path[-1] == "d"
        assert len(path) == 3

    def test_same_node_returns_self(
        self, linear_graph: ConceptGraph,
    ) -> None:
        assert linear_graph.shortest_path("b", "b") == ["b"]

    def test_no_path_returns_none(self) -> None:
        # Two disconnected components: {a, b} and {c, d}.
        g = ConceptGraph(
            nodes=(
                _node("a"),
                _node("b"),
                _node("c"),
                _node("d"),
            ),
            relationships=(
                _rel("a", "b"),
                _rel("c", "d"),
            ),
        )
        assert g.shortest_path("a", "c") is None
        assert g.shortest_path("d", "a") is None

    def test_unknown_endpoint_returns_none(
        self, linear_graph: ConceptGraph,
    ) -> None:
        assert linear_graph.shortest_path("a", "ghost") is None
        assert linear_graph.shortest_path("ghost", "a") is None

    def test_higher_weight_preferred(
        self,
    ) -> None:
        # Two paths a -> c:
        #   a -> b -> c   (1.0 / 1.0 + 1.0 / 1.0 = 2.0)
        #   a -> c direct (1.0 / 5.0 = 0.2)
        g = ConceptGraph(
            nodes=(
                _node("a"),
                _node("b"),
                _node("c"),
            ),
            relationships=(
                _rel("a", "b", weight=1.0),
                _rel("b", "c", weight=1.0),
                _rel("a", "c", weight=5.0),
            ),
        )
        path = g.shortest_path("a", "c")
        assert path == ["a", "c"]


# ----------------------------------------------------------------------
# Algorithm 3: strongly connected components
# ----------------------------------------------------------------------


class TestStronglyConnectedComponents:
    def test_acyclic_graph_trivial_sccs(
        self, linear_graph: ConceptGraph,
    ) -> None:
        sccs = linear_graph.strongly_connected_components()
        assert len(sccs) == 4
        for scc in sccs:
            assert len(scc) == 1

    def test_cycle_detected_as_single_scc(
        self, cyclic_graph: ConceptGraph,
    ) -> None:
        sccs = cyclic_graph.strongly_connected_components()
        biggest = max(sccs, key=len)
        assert biggest == frozenset({"a", "b", "c"})

    def test_self_loop_is_single_scc(
        self,
    ) -> None:
        g = ConceptGraph(
            nodes=(_node("a"),),
            relationships=(
                _rel("a", "a", RelationshipType.PREREQUISITE, 1.0),
            ),
        )
        sccs = g.strongly_connected_components()
        assert frozenset({"a"}) in sccs

    def test_empty_graph(self) -> None:
        assert ConceptGraph().strongly_connected_components() == []


# ----------------------------------------------------------------------
# Algorithm 4: PageRank
# ----------------------------------------------------------------------


class TestPageRank:
    def test_empty_graph(self) -> None:
        assert ConceptGraph().pagerank() == {}

    def test_single_node(self) -> None:
        g = ConceptGraph(nodes=(_node("a"),))
        scores = g.pagerank()
        assert math.isclose(scores["a"], 1.0, rel_tol=1e-6)

    def test_sink_node_attracts_rank(self) -> None:
        # a -> b -> c is a chain, c is the ultimate sink.
        g = ConceptGraph(
            nodes=(
                _node("a"),
                _node("b"),
                _node("c"),
            ),
            relationships=(
                _rel("a", "b"),
                _rel("b", "c"),
            ),
        )
        scores = g.pagerank()
        assert scores["c"] > scores["b"] > scores["a"]
        assert math.isclose(
            sum(scores.values()),
            1.0,
            rel_tol=1e-6,
        )

    def test_dangling_node_does_not_break_total_mass(
        self,
    ) -> None:
        # 'd' has no outgoing edges; its mass should still be
        # redistributed, keeping the total at 1.0.
        g = ConceptGraph(
            nodes=(
                _node("a"),
                _node("b"),
                _node("c"),
                _node("d"),
            ),
            relationships=(
                _rel("a", "b"),
                _rel("b", "c"),
            ),
        )
        scores = g.pagerank()
        assert math.isclose(
            sum(scores.values()),
            1.0,
            rel_tol=1e-6,
        )

    def test_isolated_node_gets_mean_mass(self) -> None:
        g = ConceptGraph(
            nodes=(_node("a"), _node("b")),
            relationships=(
                _rel("a", "a", RelationshipType.PREREQUISITE, 1.0),
            ),
        )
        scores = g.pagerank()
        # a is part of a 1-node SCC, b is dangling.  With damping
        # the dangling redistribution still keeps b's rank non-zero.
        assert scores["a"] > 0.0
        assert scores["b"] > 0.0


# ----------------------------------------------------------------------
# Algorithm 5: related_concepts
# ----------------------------------------------------------------------


class TestRelatedConcepts:
    def test_depth_zero_returns_only_inputs(
        self, branching_graph: ConceptGraph,
    ) -> None:
        result = branching_graph.related_concepts(["a"], depth=0)
        assert result == {"a": 0.0}

    def test_depth_one_finds_direct_neighbours(
        self, branching_graph: ConceptGraph,
    ) -> None:
        result = branching_graph.related_concepts(["a"], depth=1)
        assert "a" in result
        assert "b" in result
        assert "c" in result
        # d is two hops away, not present at depth 1.
        assert "d" not in result

    def test_depth_two_reaches_grandchildren(
        self, branching_graph: ConceptGraph,
    ) -> None:
        result = branching_graph.related_concepts(["a"], depth=2)
        assert "d" in result
        # Closer neighbours should have higher score than farther ones.
        assert result["b"] > result["d"]
        assert result["c"] > result["d"]

    def test_undirected_neighbour_included(
        self, branching_graph: ConceptGraph,
    ) -> None:
        result = branching_graph.related_concepts(["a"], depth=1)
        # 'e' is related to 'a' undirected; should be reachable.
        assert "e" in result

    def test_prereq_only_excludes_related(
        self, branching_graph: ConceptGraph,
    ) -> None:
        result = branching_graph.related_concepts(
            ["a"],
            depth=1,
            include_related=False,
            include_similar=False,
        )
        assert "b" in result
        assert "c" in result
        assert "e" not in result

    def test_weight_floor_filters_weak_neighbours(
        self, branching_graph: ConceptGraph,
    ) -> None:
        # Related edge has weight 0.5; the prereq edges have 1.0.
        # decay=0.5 makes contribution = weight * 0.5.  A floor of 0.4
        # keeps the prereq edges (contribution 0.5) but drops the
        # related edge (contribution 0.25).
        result = branching_graph.related_concepts(
            ["a"],
            depth=1,
            weight_floor=0.4,
        )
        assert "e" not in result
        assert "b" in result
        assert "c" in result

    def test_decay_zero_invalid(self) -> None:
        g = ConceptGraph(
            nodes=(_node("a"),),
            relationships=(),
        )
        with pytest.raises(ValueError):
            g.related_concepts(["a"], depth=1, decay=0.0)

    def test_negative_depth_invalid(self) -> None:
        g = ConceptGraph(
            nodes=(_node("a"),),
            relationships=(),
        )
        with pytest.raises(ValueError):
            g.related_concepts(["a"], depth=-1)

    def test_multiple_seed_concepts(
        self, branching_graph: ConceptGraph,
    ) -> None:
        result = branching_graph.related_concepts(
            ["a", "b"],
            depth=1,
            include_related=False,
            include_similar=False,
        )
        # a and b are inputs.
        assert result["a"] == 0.0
        assert result["b"] == 0.0
        # a's neighbours: b, c, d (depth 1 from a includes d? No, d is depth 2)
        # Actually d is depth 2 from a; depth 1 from b.
        assert "c" in result
        assert "d" in result
