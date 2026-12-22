"""Build a :class:`ConceptGraph` from the ALOF concept registry.

This module does **not** read the registry directly: it accepts an
already-loaded iterable of :class:`Concept` objects (typically from
:class:`~backend.infrastructure.knowledge.json_concept_repository.JsonConceptRepository`)
and an iterable of raw relationship records, then assembles a fully
validated :class:`ConceptGraph`.

Why a separate module
---------------------
The registry file does not carry relationships; relationships are
defined per-algorithm in the ALOF benchmark seeds.  This module
encapsulates the assembly policy so that:

- The registry file format stays unchanged.
- :class:`JsonConceptRepository` stays a pure read-only concept
  index.
- The benchmark runner can keep using the registry directly
  without going through the concept graph.

Public API
----------
- :func:`build_concept_graph`: build from an in-memory list.
- :class:`GraphSeeder`: helper that reads a relationships JSON file
  and produces a :class:`ConceptGraph` ready to plug into the
  retrieval / diagnosis layers.

The seeder is intentionally tiny and side-effect free: no
environment variables, no logging, no LLM.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from backend.domain.knowledge.concept import Concept
from backend.domain.knowledge.concept_graph import ConceptGraph
from backend.domain.knowledge.concept_relationship import (
    ConceptRelationship,
    RelationshipType,
)


class GraphSeedError(ValueError):
    """Raised when the relationship seed cannot be interpreted."""


class SeedEdgeRecord(BaseModel):
    """A single relationship record as it appears in a seed file.

    Mirrors the JSON layout used by the ALOF dataset seeds::

        {"source_id": "fraction_addition",
         "target_id": "fraction_subtraction",
         "type": "prerequisite",
         "weight": 0.8}

    ``model_config`` is permissive so that a seed file may carry
    extra fields (provenance, author, etc.) without breaking the
    parser.
    """

    source_id: str
    target_id: str
    type: RelationshipType
    weight: float = 1.0
    source: str = "seed"

    model_config = ConfigDict(extra="ignore")


class GraphSeedReport(BaseModel):
    """Summary of a seed-merge operation.

    Returned alongside the :class:`ConceptGraph` so callers can
    audit which relationships were applied, which were dropped, and
    which concepts were not present in the registry.
    """

    applied: int
    skipped_missing_nodes: int
    skipped_zero_weight: int
    missing_concepts: list[str] = Field(default_factory=list)

    model_config = ConfigDict(arbitrary_types_allowed=True)


def build_concept_graph(
    concepts: Iterable[Concept],
    relationships: Iterable[
        ConceptRelationship | SeedEdgeRecord | dict[str, object],
    ],
) -> tuple[ConceptGraph, GraphSeedReport]:
    """Build a graph from in-memory data.

    The function is forgiving: it does not raise when a
    relationship references a concept that is missing from
    ``concepts``.  Instead it records the miss in the returned
    :class:`GraphSeedReport` so the caller can decide whether to
    warn or to fail.

    The reason for being forgiving: during dataset construction it
    is common to grow the relationship set before the concept set
    has been finalised.  A loud failure would block otherwise
    useful work.
    """
    nodes = tuple(concepts)
    nodes_by_id = {node.concept_id: node for node in nodes}

    applied = 0
    skipped_missing = 0
    missing_concepts: set[str] = set()
    skipped_zero = 0
    edges: list[ConceptRelationship] = []

    for raw in relationships:
        if isinstance(raw, ConceptRelationship):
            edge = raw
        elif isinstance(raw, SeedEdgeRecord):
            edge = ConceptRelationship(
                source_id=raw.source_id,
                target_id=raw.target_id,
                type=raw.type,
                weight=raw.weight,
                source=raw.source,
            )
        elif isinstance(raw, dict):
            try:
                record = SeedEdgeRecord.model_validate(raw)
            except Exception as exc:
                raise GraphSeedError(
                    f"invalid relationship record: {raw}",
                ) from exc
            edge = ConceptRelationship(
                source_id=record.source_id,
                target_id=record.target_id,
                type=record.type,
                weight=record.weight,
                source=record.source,
            )
        else:
            raise GraphSeedError(
                f"unsupported relationship type: {type(raw).__name__}",
            )

        if edge.weight <= 0.0:
            skipped_zero += 1
            continue

        if (
            edge.source_id not in nodes_by_id
            or edge.target_id not in nodes_by_id
        ):
            skipped_missing += 1
            missing_concepts.add(edge.source_id)
            missing_concepts.add(edge.target_id)
            continue

        edges.append(edge)
        applied += 1

    graph = ConceptGraph(
        nodes=nodes,
        relationships=tuple(edges),
    )

    report = GraphSeedReport(
        applied=applied,
        skipped_missing_nodes=skipped_missing,
        skipped_zero_weight=skipped_zero,
        missing_concepts=sorted(missing_concepts),
    )

    return graph, report


class GraphSeeder(BaseModel):
    """File-backed seeder for :class:`ConceptGraph`.

    Parameters
    ----------
    relationships_path:
        Path to a JSON file that contains a list of relationship
        records (see :class:`SeedEdgeRecord`).
    graph:
        Pre-built graph to merge the relationships into.  When
        ``None`` the seeder builds the graph from ``concepts``
        (which then must be supplied through :meth:`seed`).
    concepts:
        Optional list of concepts.  Used when ``graph`` is ``None``
        to construct the underlying :class:`ConceptGraph`.
    """

    relationships_path: str | Path | None = None
    graph: ConceptGraph | None = None
    concepts: tuple[Concept, ...] = Field(default_factory=tuple)

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def seed(
        self,
    ) -> tuple[ConceptGraph, GraphSeedReport]:
        """Apply the seed file on top of the current graph.

        Returns the merged graph and a :class:`GraphSeedReport`.
        Missing concepts in the relationships are reported but
        dropped from the resulting graph.
        """
        records = self._read_records()

        if self.graph is not None:
            base_concepts = list(self.graph.nodes)
        else:
            base_concepts = list(self.concepts)

        return build_concept_graph(
            concepts=base_concepts,
            relationships=records,
        )

    def seed_into(
        self,
        graph: ConceptGraph,
    ) -> tuple[ConceptGraph, GraphSeedReport]:
        """Seed a new graph that *grows* ``graph`` with the
        referenced concepts.

        This is the convenience path used by the ALOF benchmark
        bootstrap: the seeder reads the relationships JSON and, for
        every concept that is referenced but not already in
        ``graph``, creates a minimal :class:`Concept` so the
        resulting graph is closed under the relationship set.

        The ``report.skipped_missing_nodes`` counter stays at 0 in
        the normal case; the ``missing_concepts`` list is empty
        because the graph is now self-contained.
        """
        records = self._read_records()
        nodes_by_id = {node.concept_id: node for node in graph.nodes}

        # Auto-extend with stub concepts.
        for raw in records:
            if not isinstance(raw, dict):
                continue
            source_id = raw.get("source_id")
            target_id = raw.get("target_id")
            for cid in (source_id, target_id):
                if not isinstance(cid, str) or not cid.strip():
                    continue
                if cid not in nodes_by_id:
                    nodes_by_id[cid] = Concept(
                        concept_id=cid,
                        name=cid,
                    )

        return build_concept_graph(
            concepts=tuple(nodes_by_id.values()),
            relationships=records,
        )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _read_records(self) -> list[dict[str, object]]:
        if self.relationships_path is None:
            return []
        path = Path(self.relationships_path)
        if not path.exists():
            raise GraphSeedError(
                f"relationships file not found: {path}",
            )
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise GraphSeedError(
                f"invalid JSON in {path}: {exc.msg}",
            ) from exc

        if isinstance(payload, dict) and "relationships" in payload:
            payload = payload["relationships"]

        if not isinstance(payload, list):
            raise GraphSeedError(
                f"{path} must contain a list of relationships",
            )

        result: list[dict[str, object]] = []
        for index, item in enumerate(payload):
            if not isinstance(item, dict):
                raise GraphSeedError(
                    f"relationship #{index} in {path} is not an object",
                )
            result.append(item)
        return result


__all__ = [
    "build_concept_graph",
    "GraphSeeder",
    "GraphSeedReport",
    "GraphSeedError",
    "SeedEdgeRecord",
]