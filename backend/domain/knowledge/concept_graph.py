"""Weighted, directed concept graph with deterministic algorithms.

This module is the spatial data structure behind the ALOF concept graph.
It is intentionally:

- **Frozen.**  A :class:`ConceptGraph` cannot be mutated after
  construction.  Adding an edge or a node means building a new graph.
  This keeps graph algorithms pure and makes results reproducible.
- **Local.**  The module does no I/O.  Constructing a graph from JSON
  is the caller's job; constructing one from in-memory data is just
  as natural.  No database, no LLM, no logging.
- **Algorithm-first.**  Every public method is an algorithm that
  returns plain Python structures (``dict``, ``list``, ``set``).  None
  of them require a separate traversal object.

The five core algorithms exposed here are the ones needed by retrieval
and diagnosis in ALOF:

1. :meth:`ConceptGraph.topological_order`  — Kahn's algorithm.  O(V+E).
2. :meth:`ConceptGraph.shortest_path`      — BFS with inverse weights.
3. :meth:`ConceptGraph.strongly_connected_components` — Tarjan.  O(V+E).
4. :meth:`ConceptGraph.pagerank`           — power iteration.  O(iter·E).
5. :meth:`ConceptGraph.related_concepts`   — BFS expansion that aggregates
   weights and respects directionality.

All of them are pure functions of the graph content: same input, same
output, no hidden state, no randomness.
"""
from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable, Mapping
from typing import Hashable

from pydantic import BaseModel, Field, PrivateAttr

from backend.domain.knowledge.concept import Concept
from backend.domain.knowledge.concept_relationship import (
    ConceptRelationship,
    RelationshipType,
)


# Numerical constants used across the algorithms.  Kept module-level
# so tests can monkeypatch them if they ever need to.
_DEFAULT_DAMPING = 0.85
_MAX_ITERATIONS = 100
_CONVERGENCE_EPSILON = 1.0e-6


class ConceptGraph(BaseModel):
    """Weighted, directed concept graph.

    Construct with an iterable of :class:`Concept` and an iterable of
    :class:`ConceptRelationship`.  Duplicate edges are merged by
    summing their weights; the last-seen ``source`` and ``metadata``
    win for the bookkeeping fields.  Edges with non-positive weight
    after merging are dropped because they cannot be used as
    ``prerequisite`` evidence.

    The graph stores both the conceptual nodes (with their rich
    payloads) and a compact adjacency view used by the algorithms.
    """

    nodes: tuple[Concept, ...] = Field(default_factory=tuple)
    relationships: tuple[ConceptRelationship, ...] = Field(
        default_factory=tuple,
    )

    # Private adjacency views.  Populated in `model_post_init` so the
    # Pydantic model stays declarative on the outside.
    _adj_out: dict[str, list[tuple[str, float]]] = PrivateAttr(
        default_factory=dict,
    )
    _adj_in: dict[str, list[tuple[str, float]]] = PrivateAttr(
        default_factory=dict,
    )
    _undirected_adj: dict[str, list[tuple[str, float]]] = PrivateAttr(
        default_factory=dict,
    )
    _nodes_by_id: dict[str, Concept] = PrivateAttr(default_factory=dict)
    _edges_by_key: dict[tuple[str, str, str], ConceptRelationship] = (
        PrivateAttr(default_factory=dict)
    )

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def model_post_init(
        self,
        __context: object,
    ) -> None:
        """Build adjacency views after Pydantic validation.

        Runs once at construction.  No I/O.
        """
        super().model_post_init(__context)

        nodes_by_id: dict[str, Concept] = {}
        for node in self.nodes:
            nodes_by_id[node.concept_id] = node

        # Merge edges by canonical key, summing weights.
        edges_by_key: dict[
            tuple[str, str, str], ConceptRelationship
        ] = {}
        for rel in self.relationships:
            key = rel.canonical_key()
            existing = edges_by_key.get(key)
            if existing is None:
                edges_by_key[key] = rel.model_copy()
                continue

            merged_weight = existing.weight + rel.weight
            edges_by_key[key] = existing.model_copy(
                update={
                    "weight": merged_weight,
                    "source": rel.source,
                    "metadata": {
                        **existing.metadata,
                        **rel.metadata,
                    },
                },
            )

        # Drop zero-weight edges; they cannot be evidence of anything.
        merged_edges = tuple(
            edge
            for edge in edges_by_key.values()
            if edge.weight > 0.0
        )

        adj_out: dict[str, list[tuple[str, float]]] = defaultdict(list)
        adj_in: dict[str, list[tuple[str, float]]] = defaultdict(list)
        undirected: dict[str, list[tuple[str, float]]] = defaultdict(list)

        for rel in merged_edges:
            adj_out[rel.source_id].append(
                (rel.target_id, rel.weight),
            )
            adj_in[rel.target_id].append(
                (rel.source_id, rel.weight),
            )
            undirected[rel.source_id].append(
                (rel.target_id, rel.weight),
            )
            undirected[rel.target_id].append(
                (rel.source_id, rel.weight),
            )

        self._nodes_by_id = nodes_by_id
        self._edges_by_key = {
            edge.canonical_key(): edge
            for edge in merged_edges
        }
        self._adj_out = dict(adj_out)
        self._adj_in = dict(adj_in)
        self._undirected_adj = dict(undirected)

    # ------------------------------------------------------------------
    # Convenience constructors
    # ------------------------------------------------------------------

    @classmethod
    def from_collections(
        cls,
        nodes: Iterable[Concept] = (),
        relationships: Iterable[ConceptRelationship] = (),
    ) -> "ConceptGraph":
        """Build a graph from in-memory iterables.

        The default constructor already accepts these, but the explicit
        name makes call sites read better.
        """
        return cls(
            nodes=tuple(nodes),
            relationships=tuple(relationships),
        )

    # ------------------------------------------------------------------
    # Basic queries
    # ------------------------------------------------------------------

    def has_node(
        self,
        concept_id: str,
    ) -> bool:
        return concept_id in self._nodes_by_id

    def get_node(
        self,
        concept_id: str,
    ) -> Concept | None:
        return self._nodes_by_id.get(concept_id)

    def edge_count(self) -> int:
        return len(self._edges_by_key)

    def node_count(self) -> int:
        return len(self._nodes_by_id)

    def all_node_ids(self) -> list[str]:
        return list(self._nodes_by_id.keys())

    def relationships_of(
        self,
        concept_id: str,
    ) -> list[ConceptRelationship]:
        """All edges incident to ``concept_id``, regardless of direction."""
        incident: list[ConceptRelationship] = []
        for edge in self._edges_by_key.values():
            if (
                edge.source_id == concept_id
                or edge.target_id == concept_id
            ):
                incident.append(edge)
        return incident

    def outgoing(
        self,
        concept_id: str,
    ) -> list[tuple[str, float]]:
        """Outgoing weighted neighbours (directed edges only)."""
        return list(self._adj_out.get(concept_id, ()))

    def incoming(
        self,
        concept_id: str,
    ) -> list[tuple[str, float]]:
        """Incoming weighted neighbours (directed edges only)."""
        return list(self._adj_in.get(concept_id, ()))

    def neighbours(
        self,
        concept_id: str,
    ) -> list[tuple[str, float]]:
        """Undirected neighbours (both directions)."""
        return list(self._undirected_adj.get(concept_id, ()))

    # ------------------------------------------------------------------
    # Algorithm 1: topological order (Kahn)
    # ------------------------------------------------------------------

    def topological_order(
        self,
    ) -> list[str]:
        """Return a topological ordering of all nodes.

        Direction considered: only ``PREREQUISITE`` and ``PARENT_OF``
        contribute to the order; undirected edges are ignored so that
        the result depends only on the partial order induced by the
        directed edges.

        Complexity: O(V + E).
        """
        in_degree: dict[str, int] = {
            node_id: 0 for node_id in self._nodes_by_id
        }

        for edge in self._edges_by_key.values():
            if not edge.is_directed():
                continue
            in_degree[edge.target_id] = (
                in_degree.get(edge.target_id, 0) + 1
            )

        queue: deque[str] = deque(
            sorted(
                node_id
                for node_id, degree in in_degree.items()
                if degree == 0
            ),
        )

        ordered: list[str] = []
        while queue:
            current = queue.popleft()
            ordered.append(current)
            for neighbour, _ in self._adj_out.get(current, ()):
                if not self._is_directed_edge(current, neighbour):
                    continue
                in_degree[neighbour] -= 1
                if in_degree[neighbour] == 0:
                    queue.append(neighbour)

        if len(ordered) != len(in_degree):
            # The graph contains a directed cycle; fall back to a
            # deterministic best-effort ordering.  Callers can use
            # ``strongly_connected_components`` to detect this.
            remaining = sorted(
                node_id
                for node_id in in_degree
                if node_id not in ordered
            )
            ordered.extend(remaining)

        return ordered

    # ------------------------------------------------------------------
    # Algorithm 2: shortest path (BFS with inverse weights)
    # ------------------------------------------------------------------

    def shortest_path(
        self,
        source: str,
        target: str,
    ) -> list[str] | None:
        """Return the lowest-cost undirected path between two nodes.

        Edge cost is ``1 / weight`` (clipped at ``1.0`` to avoid
        division-by-zero) so that strongly-weighted edges are
        preferred.  The traversal ignores direction since
        ``prerequisite`` chains can be queried in either sense
        (e.g. "what is between A and B?").

        Returns ``None`` when no path exists.  When ``source == target``
        the returned path is ``[source]``.

        Complexity: O(V + E) in the worst case.
        """
        if source not in self._nodes_by_id:
            return None
        if target not in self._nodes_by_id:
            return None
        if source == target:
            return [source]

        # priority queue implemented by a sorted list because the
        # graphs ALOF deals with are small (hundreds of nodes).
        frontier: list[tuple[float, str, list[str]]] = [
            (0.0, source, [source]),
        ]
        best_cost: dict[str, float] = {source: 0.0}

        while frontier:
            cost, current, path = frontier.pop(0)
            if current == target:
                return path

            if cost > best_cost.get(current, float("inf")):
                continue

            for neighbour, weight in self._undirected_adj.get(
                current, (),
            ):
                if neighbour in path:
                    continue
                step_cost = 1.0 / max(weight, 1.0)
                new_cost = cost + step_cost
                if new_cost < best_cost.get(neighbour, float("inf")):
                    best_cost[neighbour] = new_cost
                    new_path = [*path, neighbour]
                    frontier.append((new_cost, neighbour, new_path))
                    frontier.sort(key=lambda item: item[0])

        return None

    # ------------------------------------------------------------------
    # Algorithm 3: strongly connected components (Tarjan)
    # ------------------------------------------------------------------

    def strongly_connected_components(
        self,
    ) -> list[frozenset[str]]:
        """Tarjan's algorithm over the directed edges.

        Returns a list of frozensets, one per SCC.  Trivial SCCs
        (single nodes with no self-loop) are included because
        downstream code uses size to decide whether a cycle is
        meaningful.

        Complexity: O(V + E).
        """
        index_counter = [0]
        stack: list[str] = []
        on_stack: set[str] = set()
        indices: dict[str, int] = {}
        lowlinks: dict[str, int] = {}
        sccs: list[frozenset[str]] = []

        def strongconnect(
            node: str,
        ) -> None:
            indices[node] = index_counter[0]
            lowlinks[node] = index_counter[0]
            index_counter[0] += 1
            stack.append(node)
            on_stack.add(node)

            for neighbour, _ in self._adj_out.get(node, ()):
                if not self._is_directed_edge(node, neighbour):
                    continue
                if neighbour not in indices:
                    strongconnect(neighbour)
                    lowlinks[node] = min(
                        lowlinks[node],
                        lowlinks[neighbour],
                    )
                elif neighbour in on_stack:
                    lowlinks[node] = min(
                        lowlinks[node],
                        indices[neighbour],
                    )

            if lowlinks[node] == indices[node]:
                component: list[str] = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                sccs.append(frozenset(component))

        for node_id in self._nodes_by_id:
            if node_id not in indices:
                strongconnect(node_id)

        return sccs

    # ------------------------------------------------------------------
    # Algorithm 4: PageRank
    # ------------------------------------------------------------------

    def pagerank(
        self,
        damping: float = _DEFAULT_DAMPING,
        max_iterations: int = _MAX_ITERATIONS,
        tolerance: float = _CONVERGENCE_EPSILON,
    ) -> dict[str, float]:
        """Power-iteration PageRank over the directed graph.

        Nodes with no outgoing edges are treated as "dangling" and
        distribute their rank uniformly across the graph, which keeps
        the stationary distribution well-defined even for sparse or
        hierarchical graphs.

        Returns a ``{node_id: score}`` mapping that sums to 1.0
        (within ``len(nodes) * tolerance``).

        Complexity: O(iterations · (V + E)).
        """
        node_ids = list(self._nodes_by_id)
        n = len(node_ids)
        if n == 0:
            return {}

        score: dict[str, float] = {node: 1.0 / n for node in node_ids}
        out_degree: dict[str, int] = {
            node: sum(
                1
                for neighbour, _ in self._adj_out.get(node, ())
                if self._is_directed_edge(node, neighbour)
            )
            for node in node_ids
        }

        for _ in range(max_iterations):
            new_score: dict[str, float] = {
                node: (1.0 - damping) / n
                for node in node_ids
            }

            dangling_total = sum(
                score[node]
                for node in node_ids
                if out_degree[node] == 0
            )
            if dangling_total > 0.0:
                share = damping * dangling_total / n
                for node in node_ids:
                    new_score[node] += share

            for source, neighbours in self._adj_out.items():
                degree = out_degree.get(source, 0)
                if degree == 0:
                    continue
                contribution = damping * score[source] / degree
                for neighbour, _ in neighbours:
                    if not self._is_directed_edge(source, neighbour):
                        continue
                    new_score[neighbour] += contribution

            diff = max(
                abs(new_score[node] - score[node])
                for node in node_ids
            )
            score = new_score
            if diff < tolerance:
                break

        return score

    # ------------------------------------------------------------------
    # Algorithm 5: related_concepts (BFS expansion with weight
    # accumulation)
    # ------------------------------------------------------------------

    def related_concepts(
        self,
        concept_ids: Iterable[str],
        *,
        depth: int = 1,
        include_prerequisite: bool = True,
        include_parent: bool = True,
        include_related: bool = True,
        include_similar: bool = True,
        weight_floor: float = 0.0,
        decay: float = 0.5,
    ) -> dict[str, float]:
        """Expand a set of concept ids to nearby concepts.

        The function performs a breadth-first walk up to ``depth``
        hops.  At each hop the edge weight is multiplied by
        ``decay ** hop`` so that farther neighbours contribute less.

        Parameters
        ----------
        concept_ids:
            Starting nodes.  Already-known nodes are included in the
            result with score 0.0 so that callers can use the result
            as a drop-in replacement for the input set.
        depth:
            Maximum number of hops.  ``0`` returns only the input set.
        include_prerequisite / include_parent / include_related /
        include_similar:
            Toggle which edge types participate.  All default to True.
        weight_floor:
            Drop any neighbour whose accumulated score is below this
            threshold.  Useful for noise reduction.
        decay:
            Multiplicative attenuation per hop.  ``1.0`` means no
            attenuation; values in ``(0, 1)`` discount farther hops.

        Returns
        -------
        dict[str, float]
            Mapping from concept id to accumulated score.  Input
            nodes are present with score 0.0.
        """
        if depth < 0:
            raise ValueError("depth must be non-negative")
        if not 0.0 < decay <= 1.0:
            raise ValueError("decay must be in (0, 1]")

        accepted: set[RelationshipType] = set()
        if include_prerequisite:
            accepted.add(RelationshipType.PREREQUISITE)
        if include_parent:
            accepted.add(RelationshipType.PARENT_OF)
        if include_related:
            accepted.add(RelationshipType.RELATED)
        if include_similar:
            accepted.add(RelationshipType.SIMILAR)

        result: dict[str, float] = {
            str(node_id): 0.0 for node_id in concept_ids
        }
        if depth == 0:
            return result

        visited: set[str] = set(result)
        frontier: list[tuple[str, int]] = [
            (str(node_id), 0) for node_id in concept_ids
        ]

        while frontier:
            current, current_depth = frontier.pop(0)
            if current_depth >= depth:
                continue
            next_depth = current_depth + 1
            attenuation = decay ** next_depth

            for neighbour, edge_weight in self._neighbours_by_types(
                current,
                accepted,
            ):
                if neighbour in visited:
                    continue
                visited.add(neighbour)
                contribution = edge_weight * attenuation
                if contribution < weight_floor:
                    continue
                result[neighbour] = (
                    result.get(neighbour, 0.0) + contribution
                )
                frontier.append((neighbour, next_depth))

        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _is_directed_edge(
        self,
        source: str,
        target: str,
    ) -> bool:
        edge = self._edges_by_key.get(
            (source, target, RelationshipType.PREREQUISITE.value),
        )
        if edge is not None:
            return True
        edge = self._edges_by_key.get(
            (source, target, RelationshipType.PARENT_OF.value),
        )
        return edge is not None

    def _neighbours_by_types(
        self,
        node_id: str,
        accepted: set[RelationshipType],
    ) -> Iterable[tuple[str, float]]:
        """Yield ``(neighbour, weight)`` for edges whose type is accepted.

        For directed types (PREREQUISITE, PARENT_OF) the function
        follows the edge in the natural direction.  For undirected
        types (RELATED, SIMILAR) it uses the undirected adjacency.
        """
        seen: set[str] = set()

        if (
            RelationshipType.PREREQUISITE in accepted
            or RelationshipType.PARENT_OF in accepted
        ):
            for neighbour, weight in self._adj_out.get(node_id, ()):
                if self._is_directed_edge(node_id, neighbour):
                    if neighbour in seen:
                        continue
                    seen.add(neighbour)
                    yield neighbour, weight

        if (
            RelationshipType.RELATED in accepted
            or RelationshipType.SIMILAR in accepted
        ):
            for neighbour, weight in self._undirected_adj.get(
                node_id, (),
            ):
                if neighbour in seen:
                    continue
                edge = self._lookup_edge(node_id, neighbour)
                if edge is None or edge.type not in accepted:
                    continue
                seen.add(neighbour)
                yield neighbour, edge.weight

    def _lookup_edge(
        self,
        a: str,
        b: str,
    ) -> ConceptRelationship | None:
        for edge in self._edges_by_key.values():
            if (
                {edge.source_id, edge.target_id} == {a, b}
                and not edge.is_directed()
            ):
                return edge
        return None


__all__ = [
    "ConceptGraph",
]
