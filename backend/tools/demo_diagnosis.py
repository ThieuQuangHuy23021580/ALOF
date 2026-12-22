"""Run one offline benchmark case through the ALOF diagnosis pipeline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from backend.application.orchestration.adaptive_learning_pipeline import (
    AdaptiveLearningPipeline,
)
from backend.application.orchestration.adaptive_learning_result import (
    AdaptiveLearningResult,
)
from backend.benchmark.ALOF.tools.gold_from_runtime import (
    build_learning_state,
)


ROOT = Path(__file__).resolve().parents[2]
DATASETS: dict[tuple[str, str], Path] = {
    ("longcontext", "easy"): Path(
        "backend/benchmark/ALOF/data/long_context/"
        "adaptive_learning_vi_longcontext_easy.jsonl"
    ),
    ("longcontext", "medium"): Path(
        "backend/benchmark/ALOF/data/long_context/"
        "adaptive_learning_vi_longcontext_medium.jsonl"
    ),
    ("multiconcept", "easy"): Path(
        "backend/benchmark/ALOF/data/multi_concept/"
        "adaptive_learning_vi_multiconcept_easy.jsonl"
    ),
    ("multiconcept", "medium"): Path(
        "backend/benchmark/ALOF/data/multi_concept/"
        "adaptive_learning_vi_multiconcept_medium.jsonl"
    ),
    ("multiconcept", "hard"): Path(
        "backend/benchmark/ALOF/data/multi_concept/"
        "adaptive_learning_vi_multiconcept_hard.jsonl"
    ),
    ("strategy", "easy"): Path(
        "backend/benchmark/ALOF/data/strategy/"
        "adaptive_learning_vi_strategy_easy.jsonl"
    ),
    ("strategy", "medium"): Path(
        "backend/benchmark/ALOF/data/strategy/"
        "adaptive_learning_vi_strategy_medium.jsonl"
    ),
    ("strategy", "hard"): Path(
        "backend/benchmark/ALOF/data/strategy/"
        "adaptive_learning_vi_strategy_hard.jsonl"
    ),
}


def load_cases(path: Path) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSON on line {line_number} of {path}: {error}"
                ) from error
            if isinstance(case, dict):
                cases.append(case)
    return cases


def value_of(value: object) -> str:
    return str(getattr(value, "value", value))


def selected_evidence(
    result: AdaptiveLearningResult,
) -> list[dict[str, object]]:
    evidence = result.evidence
    by_id: dict[str, dict[str, object]] = {}

    for source in (
        "relevant_interactions",
        "related_interactions",
        "recent_interactions",
    ):
        for interaction in getattr(evidence, source):
            identity = interaction.id
            row = by_id.setdefault(
                identity,
                {
                    "question_id": interaction.question_id,
                    "question": interaction.question,
                    "answer": interaction.answer,
                    "correct": interaction.correct,
                    "concept_ids": interaction.concept_ids,
                    "timestamp": interaction.timestamp.isoformat(),
                    "sources": [],
                },
            )
            sources = row["sources"]
            if isinstance(sources, list):
                sources.append(source.removesuffix("_interactions"))

    return list(by_id.values())


def build_output(case: dict[str, Any]) -> dict[str, object]:
    task = case.get("current_task") or {}
    question = str(task.get("question") or task.get("content") or "")
    concept_ids = [str(value) for value in (task.get("concept_ids") or [])]
    state = build_learning_state(case)

    result = AdaptiveLearningPipeline().run(
        learning_state=state,
        current_question=question,
        related_concept_ids=concept_ids,
        primary_concept_ids=concept_ids,
    )

    raw_patterns = result.diagnosis.metadata.get(
        "temporal_error_patterns",
        {},
    )
    temporal_patterns = raw_patterns if isinstance(raw_patterns, dict) else {}

    diagnoses: dict[str, dict[str, object]] = {}
    concept_ids_to_show = (
        result.diagnosis.primary_concepts
        or list(result.diagnosis.concepts)
    )
    for concept_id in concept_ids_to_show:
        diagnosis = result.diagnosis.concepts[concept_id]
        pattern = temporal_patterns.get(concept_id, {})
        pattern_data = pattern if isinstance(pattern, dict) else {}
        diagnoses[concept_id] = {
            "level": value_of(diagnosis.level),
            "mastery": round(diagnosis.mastery, 3),
            "accuracy": round(diagnosis.accuracy, 3),
            "evidence_count": diagnosis.evidence_count,
            "weakness_signal": diagnosis.weakness_signal,
            "transfer_deficit_signal": diagnosis.transfer_deficit_signal,
            "temporal_pattern": pattern_data.get("pattern"),
            "recent_error_pressure": pattern_data.get(
                "recent_error_pressure"
            ),
            "persistence_score": pattern_data.get("persistence_score"),
            "recovery_score": pattern_data.get("recovery_score"),
            "instability_score": pattern_data.get("instability_score"),
            "retention_risk": pattern_data.get("retention_risk"),
            "confidence": pattern_data.get("confidence"),
        }

    action = result.teaching_action
    evidence_rows = selected_evidence(result)
    task_result = {
        "case_id": case.get("case_id"),
        "question": question,
        "concept_ids": concept_ids,
        "history_count": len(state.interactions),
        "evidence_count": len(evidence_rows),
        "evidence": evidence_rows,
        "diagnosis": {
            "primary_concepts": result.diagnosis.primary_concepts,
            "weak_concepts": result.diagnosis.weak_concepts,
            "transfer_deficit_concepts": (
                result.diagnosis.transfer_deficit_concepts
            ),
            "concepts": diagnoses,
        },
        "teaching_action": {
            "action": value_of(action.action),
            "strategy": value_of(action.strategy),
            "difficulty": action.difficulty,
            "focus_concepts": action.focus_concepts,
            "reason": action.reason,
        },
    }

    expected = case.get("expected") or {}
    if expected:
        task_result["reference"] = {
            "diagnosis": expected.get("diagnosis"),
            "teaching_action": expected.get("strategy"),
            "note": "Nhãn tham chiếu của dataset; không được đưa vào pipeline.",
        }

    return task_result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Chạy một case benchmark qua pipeline truy xuất bằng chứng, "
            "chẩn đoán tri thức và chọn hành động dạy của ALOF."
        )
    )
    parser.add_argument(
        "--case-id",
        default="adaptive_st_051",
        help="ID case cần chạy (mặc định: adaptive_st_051).",
    )
    parser.add_argument(
        "--dataset",
        choices=("longcontext", "multiconcept", "strategy"),
        default="strategy",
        help="Nhóm dữ liệu (mặc định: strategy).",
    )
    parser.add_argument(
        "--difficulty",
        choices=("easy", "medium", "hard"),
        default="medium",
        help="Mức độ case (mặc định: medium).",
    )
    parser.add_argument(
        "--list-cases",
        action="store_true",
        help="Liệt kê case trong dataset đã chọn rồi thoát.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="In kết quả JSON gọn, thuận tiện lưu hoặc pipe sang công cụ khác.",
    )
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args()
    relative_path = DATASETS.get((args.dataset, args.difficulty))
    if relative_path is None:
        available = ", ".join(
            f"{dataset}/{difficulty}"
            for dataset, difficulty in sorted(DATASETS)
        )
        raise SystemExit(
            f"Dataset {args.dataset}/{args.difficulty} không có. "
            f"Các lựa chọn hiện có: {available}"
        )

    dataset_path = ROOT / relative_path
    if not dataset_path.is_file():
        raise SystemExit(f"Không tìm thấy dataset: {dataset_path}")

    cases = load_cases(dataset_path)
    if args.list_cases:
        for case in cases:
            print(case.get("case_id", "<missing-case-id>"))
        return 0

    case = next(
        (row for row in cases if str(row.get("case_id")) == args.case_id),
        None,
    )
    if case is None:
        raise SystemExit(
            f"Không tìm thấy case '{args.case_id}' trong "
            f"{args.dataset}/{args.difficulty}. "
            "Dùng --list-cases để xem các ID hợp lệ."
        )

    output = build_output(case)
    print(json.dumps(output, ensure_ascii=False, indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
