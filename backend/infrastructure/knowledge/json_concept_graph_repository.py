"""JSON-backed implementation of :class:`ConceptGraphRepository`.

This module deliberately does **not** read the existing concept
registry file (which is owned by ``JsonConceptRepository``).  The
concept graph has a different shape: it carries relationships
*between* concepts, not just the concepts themselves.  Reading the
registry would force this module to silently invent an empty
relationship set, which is misleading.

Two JSON layouts are supported:

1. **Bare graph**::

       {"nodes": [...], "relationships": [...]}

2. **Namespaced graph** (so a single file can hold several graphs)::

       {"graphs": {"default": {...}, "v2": {...}}}

   The loader accepts a ``graph_name`` argument that picks which
   namespace to read; defaults to ``"default"``.

Anything that cannot be parsed is reported as
:class:`ConceptGraphLoadError` with the offending path.  Unknown
relationship types raise :class:`ValueError` so that typos in the
data do not silently disappear.

The module is the *only* place where JSON shape is interpreted, so
callers always receive validated Pydantic objects.
"""
from __future__ import annotations

import json
from pathlib import Path

from backend.domain.knowledge.concept import Concept
from backend.domain.knowledge.concept_graph import ConceptGraph
from backend.domain.knowledge.concept_graph_repository import (
    ConceptGraphRepository,
)
from backend.domain.knowledge.concept_relationship import (
    ConceptRelationship,
    RelationshipType,
)


class ConceptGraphLoadError(ValueError):
    """Raised when the JSON file cannot be parsed into a graph."""


class JsonConceptGraphRepository(
    ConceptGraphRepository,
):
    """Load a :class:`ConceptGraph` from a JSON file on disk.

    Parameters
    ----------
    path:
        File to load.  Required — the in-process default is
        deliberately ``None`` so that the constructor never silently
        reads a "current" graph.  Callers that want a default can use
        :data:`DEFAULT_CONCEPT_GRAPH_PATH`.
    graph_name:
        Which entry to read from the ``"graphs"`` namespace.  Ignored
        when the file uses the bare layout.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        graph_name: str = "default",
    ) -> None:
        self._path = Path(path)
        self._graph_name = graph_name
        self._graph: ConceptGraph = self._load()

    # ------------------------------------------------------------------
    # ConceptGraphRepository API
    # ------------------------------------------------------------------

    def get_graph(self) -> ConceptGraph:
        return self._graph

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _load(self) -> ConceptGraph:
        if not self._path.exists():
            raise ConceptGraphLoadError(
                f"concept graph file not found: {self._path}",
            )

        try:
            payload = json.loads(
                self._path.read_text(encoding="utf-8"),
            )
        except json.JSONDecodeError as exc:
            raise ConceptGraphLoadError(
                f"invalid JSON in {self._path}: {exc.msg}",
            ) from exc

        if not isinstance(payload, dict):
            raise ConceptGraphLoadError(
                f"{self._path} must contain a JSON object at the top level",
            )

        if "graphs" in payload:
            graphs = payload.get("graphs") or {}
            if not isinstance(graphs, dict):
                raise ConceptGraphLoadError(
                    f"'graphs' in {self._path} must be an object",
                )
            if self._graph_name not in graphs:
                raise ConceptGraphLoadError(
                    f"graph '{self._graph_name}' not found in {self._path}; "
                    f"available: {sorted(graphs.keys())}",
                )
            graph_payload = graphs[self._graph_name]
        else:
            graph_payload = payload

        return _build_graph_from_payload(
            graph_payload,
            source=str(self._path),
        )

    @property
    def path(self) -> Path:
        """Path the repository was constructed from.  Useful for diagnostics."""
        return self._path


# ----------------------------------------------------------------------
# Free helpers (kept module-level so tests can call them directly)
# ----------------------------------------------------------------------


def build_graph_from_payload(
    payload: dict[str, object],
) -> ConceptGraph:
    """Public wrapper around :func:`_build_graph_from_payload`.

    Exposed for callers that already have a parsed dict (for example,
    the multi-graph tests).
    """
    return _build_graph_from_payload(
        payload,
        source="<dict>",
    )


def _build_graph_from_payload(
    payload: object,
    *,
    source: str,
) -> ConceptGraph:
    if not isinstance(payload, dict):
        raise ConceptGraphLoadError(
            f"graph payload from {source} must be an object",
        )

    raw_nodes = payload.get("nodes", ())
    if not isinstance(raw_nodes, list):
        raise ConceptGraphLoadError(
            f"'nodes' in {source} must be a list",
        )

    raw_relationships = payload.get("relationships", ())
    if not isinstance(raw_relationships, list):
        raise ConceptGraphLoadError(
            f"'relationships' in {source} must be a list",
        )

    nodes: list[Concept] = []
    for index, raw in enumerate(raw_nodes):
        if not isinstance(raw, dict):
            raise ConceptGraphLoadError(
                f"node #{index} in {source} is not an object",
            )
        nodes.append(_concept_from_raw(raw, source, index))

    relationships: list[ConceptRelationship] = []
    for index, raw in enumerate(raw_relationships):
        if not isinstance(raw, dict):
            raise ConceptGraphLoadError(
                f"relationship #{index} in {source} is not an object",
            )
        relationships.append(
            _relationship_from_raw(raw, source, index),
        )

    return ConceptGraph(
        nodes=tuple(nodes),
        relationships=tuple(relationships),
    )


def _concept_from_raw(
    raw: dict[str, object],
    source: str,
    index: int,
) -> Concept:
    concept_id = raw.get("concept_id")
    if not isinstance(concept_id, str) or not concept_id.strip():
        raise ConceptGraphLoadError(
            f"node #{index} in {source} is missing a non-empty 'concept_id'",
        )

    name = raw.get("name") or raw.get("canonical_name")
    if not isinstance(name, str) or not name.strip():
        raise ConceptGraphLoadError(
            f"node {concept_id!r} in {source} is missing a non-empty 'name'",
        )

    aliases_raw = raw.get("aliases") or []
    if not isinstance(aliases_raw, list):
        raise ConceptGraphLoadError(
            f"node {concept_id!r} in {source} has a non-list 'aliases'",
        )
    aliases = [
        str(item).strip()
        for item in aliases_raw
        if str(item).strip()
    ]

    metadata_raw = raw.get("metadata") or {}
    if not isinstance(metadata_raw, dict):
        raise ConceptGraphLoadError(
            f"node {concept_id!r} in {source} has a non-object 'metadata'",
        )

    return Concept(
        concept_id=concept_id.strip(),
        name=name.strip(),
        description=str(raw.get("description") or ""),
        domain=str(raw.get("domain") or ""),
        parent_concept_id=(
            str(raw["parent_concept_id"]).strip()
            if raw.get("parent_concept_id")
            else None
        ),
        difficulty=(
            str(raw["difficulty"]).strip()
            if raw.get("difficulty")
            else None
        ),
        status=str(raw.get("status") or "active"),
        aliases=aliases,
        metadata={
            str(key): value
            for key, value in metadata_raw.items()
        },
    )


def _relationship_from_raw(
    raw: dict[str, object],
    source: str,
    index: int,
) -> ConceptRelationship:
    source_id = raw.get("source_id")
    target_id = raw.get("target_id")
    if not isinstance(source_id, str) or not source_id.strip():
        raise ConceptGraphLoadError(
            f"relationship #{index} in {source} is missing 'source_id'",
        )
    if not isinstance(target_id, str) or not target_id.strip():
        raise ConceptGraphLoadError(
            f"relationship #{index} in {source} is missing 'target_id'",
        )

    type_raw = raw.get("type")
    if not isinstance(type_raw, str):
        raise ConceptGraphLoadError(
            f"relationship {source_id}-{target_id} in {source} "
            f"is missing a string 'type'",
        )
    try:
        rel_type = RelationshipType(type_raw)
    except ValueError as exc:
        raise ConceptGraphLoadError(
            f"relationship {source_id}-{target_id} in {source} "
            f"has unknown type {type_raw!r}; "
            f"valid: {[t.value for t in RelationshipType]}",
        ) from exc

    weight_raw = raw.get("weight", 1.0)
    weight = float(weight_raw)

    return ConceptRelationship(
        source_id=source_id.strip(),
        target_id=target_id.strip(),
        type=rel_type,
        weight=weight,
        source=str(raw.get("source") or "manual"),
        metadata={
            str(key): value
            for key, value in (raw.get("metadata") or {}).items()
        },
    )


__all__ = [
    "JsonConceptGraphRepository",
    "ConceptGraphLoadError",
    "build_graph_from_payload",
]