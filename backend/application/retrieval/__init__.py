"""Retrieval-layer utilities.

Modules in this package provide composable re-rankers that operate
on top of the baseline evidence selection.  They are intentionally
opt-in: importing or instantiating them never changes the behaviour
of the existing baseline ranking.
"""

from backend.application.retrieval.concept_graph_evidence_ranker import (
    ConceptGraphEvidenceRanker,
)

__all__ = [
    "ConceptGraphEvidenceRanker",
]