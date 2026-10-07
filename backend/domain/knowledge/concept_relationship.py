"""Canonical concept-relationship data model.

This module defines the smallest data unit of the ALOF concept graph.
It is intentionally a pure Pydantic model with no I/O, no LLM, and no
dependency on the rest of the application.  Anything in the codebase
that needs to talk about relationships between concepts can import
this module without dragging in additional infrastructure.

Design contract
---------------
- Immutable from the consumer's perspective: instances are valid Pydantic
  v2 models, so attribute assignment is rejected by default.
- Serializable: ``.model_dump()`` and ``.model_dump_json()`` are the
  supported ways to move instances across process boundaries.
- Source-traceable: every relationship remembers where it came from
  (``manual``, ``dataset``, ``learned``) so that downstream code can
  decide how much to trust a given edge.
"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class RelationshipType(str, Enum):
    """Closed vocabulary of supported relationship kinds.

    Keeping the set closed lets graph algorithms reason about the
    directionality of each edge without having to look at the payload.
    """

    PREREQUISITE = "prerequisite"
    """A must be mastered before B can be learned.  Directed: A -> B."""

    RELATED = "related"
    """A and B frequently co-occur, with no ordering implied.  Undirected."""

    SIMILAR = "similar"
    """A and B can substitute for one another in exercises.  Undirected."""

    PARENT_OF = "parent_of"
    """A is the abstract parent concept of B.  Directed: A -> B."""


class ConceptRelationship(BaseModel):
    """A single directed (or undirected) edge in the concept graph.

    Attributes
    ----------
    source_id:
        The concept on the tail side of a directed edge.  For undirected
        types (``RELATED``, ``SIMILAR``) this is the lexicographically
        smaller id after canonicalisation, so the same edge never
        appears twice in the opposite direction.
    target_id:
        The concept on the head side of a directed edge.  For undirected
        types this is the lexicographically larger id.
    type:
        The kind of relationship; see :class:`RelationshipType`.
    weight:
        Edge weight.  Must be non-negative.  ``0.0`` is allowed and
        means "this edge exists but contributes no signal" (e.g. an
        analyser decided the relationship is too weak to act on).
    source:
        Provenance tag.  ``"manual"`` for hand-curated edges, ``"dataset"``
        for edges extracted from the ALOF benchmark dataset, ``"learned"``
        for edges inferred by an analyser.  Downstream code is free to
        filter on this.
    metadata:
        Free-form extra information.  Kept small; big payloads should live
        on the related :class:`~backend.domain.knowledge.concept.Concept`.
    """

    source_id: str
    target_id: str
    type: RelationshipType
    weight: float = 1.0
    source: str = "manual"
    metadata: dict[str, object] = Field(default_factory=dict)

    @field_validator("weight")
    @classmethod
    def _weight_non_negative(
        cls,
        value: float,
    ) -> float:
        if value < 0.0 or value != value:  # second check catches NaN
            raise ValueError(
                "weight must be a finite non-negative number"
            )
        return float(value)

    @field_validator("source_id", "target_id")
    @classmethod
    def _ids_non_empty(
        cls,
        value: str,
    ) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("concept id must be a non-empty string")
        return cleaned

    def is_directed(self) -> bool:
        """Whether this edge has a meaningful direction.

        Used by traversal code to decide whether to follow the edge
        both ways or only one way.
        """
        return self.type in {
            RelationshipType.PREREQUISITE,
            RelationshipType.PARENT_OF,
        }

    def canonical_key(self) -> tuple[str, str, str]:
        """Return a stable key for de-duplication.

        Two edges with the same canonical key represent the same
        relationship regardless of how their ``source``/``target`` were
        originally written (in particular, undirected edges are
        normalised so ``(A, B, RELATED)`` and ``(B, A, RELATED)`` collapse
        to the same key).
        """
        if self.is_directed():
            return (
                self.source_id,
                self.target_id,
                self.type.value,
            )
        pair = sorted(
            (self.source_id, self.target_id),
        )
        return (pair[0], pair[1], self.type.value)
