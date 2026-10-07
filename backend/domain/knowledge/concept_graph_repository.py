"""Repository contract for the concept graph.

This module deliberately extends — rather than modifies — the existing
:class:`~backend.domain.knowledge.concept_repository.ConceptRepository`.
Reasons:

- ``ConceptRepository`` is concerned with the registry (a flat list of
  named concepts); ``ConceptGraphRepository`` is concerned with the
  graph (concepts joined by typed relationships and ready to be queried
  with the algorithms on :class:`ConceptGraph`).
- Existing call sites that depend on ``ConceptRepository`` (e.g. the
  ALOF benchmark's :class:`JsonConceptRepository`) keep working with
  zero changes.  New call sites that need the graph opt in.
- The two repositories can be wired together by injecting one into
  the other, but neither has to know about the other at import time.

The default implementation (:class:`InMemoryConceptGraphRepository`)
ships a zero-edge graph and exposes ``set_graph`` for tests; the
JSON-backed implementation is in
``backend.infrastructure.knowledge.json_concept_graph_repository``.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from backend.domain.knowledge.concept_graph import ConceptGraph


class ConceptGraphRepository(ABC):
    """Storage abstraction for a :class:`ConceptGraph`.

    Implementations are expected to be read-mostly: a small graph
    is loaded once at startup and then queried many times.  Mutations
    are not part of the contract because they would change the
    reproducibility guarantees that the ALOF benchmark relies on.

    The repository is **not** responsible for graph algorithms.  Call
    :meth:`get_graph` and use the returned object's methods directly.
    """

    @abstractmethod
    def get_graph(self) -> ConceptGraph:
        """Return the stored graph.

        The returned object is the canonical instance; caching
        implementations may return the same Python object on repeated
        calls.
        """
        raise NotImplementedError


class InMemoryConceptGraphRepository(ConceptGraphRepository):
    """In-process graph repository backed by a single :class:`ConceptGraph`.

    Useful for tests and for callers that build the graph
    programmatically (e.g. the seeders used by the ALOF dataset
    bootstrap).

    The default state is the empty graph; callers are expected to
    inject a populated graph through :meth:`set_graph` (or the
    constructor) before calling :meth:`get_graph`.
    """

    def __init__(
        self,
        graph: ConceptGraph | None = None,
    ) -> None:
        self._graph: ConceptGraph = graph or ConceptGraph()

    def set_graph(
        self,
        graph: ConceptGraph,
    ) -> None:
        """Replace the stored graph.

        This is the single mutation point of the in-memory
        repository.  There is no incremental ``add_node`` /
        ``add_edge`` because the underlying :class:`ConceptGraph` is
        immutable; clients that need to compose should build a new
        graph and call ``set_graph``.
        """
        self._graph = graph

    def get_graph(self) -> ConceptGraph:
        return self._graph


__all__ = [
    "ConceptGraphRepository",
    "InMemoryConceptGraphRepository",
]