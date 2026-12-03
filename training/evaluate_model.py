"""Evaluate SkillBridge's Groq analysis against prepared JSONL labels.

The default is intentionally a small sample. Use --limit only after reviewing
estimated Groq usage and confirming the source-data license permits this use.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from statistics import mean

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.groq_service import GapAnalysisError, analyze_with_groq


def normalized(values: list[str]) -> set[str]:
    return {value.casefold().strip() for value in values if value.strip()}


def f1(expected: list[str], predicted: list[str]) -> tuple[float, float, float]:
    truth, found = normalized(expected), normalized(predicted)
    if not truth and not found:
        return 1.0, 1.0, 1.0
    overlap = len(truth & found)
    precision = overlap / len(found) if found else 0.0
    recall = overlap / len(truth) if truth else 0.0
    return precision, recall, (2 * precision * recall / (precision + recall) if precision + recall else 0.0)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/processed/test.jsonl"))
    parser.add_argument("--limit", type=int, default=10, help="Number of records to send to Groq (default: 10).")
    parser.add_argument("--output", type=Path, default=Path("data/evaluations/latest.json"))
    args = parser.parse_args()
    if args.limit < 1:
        raise SystemExit("--limit must be at least 1")

    records = []
    with args.input.open(encoding="utf-8") as source:
        for line in source:
            if line.strip():
                records.append(json.loads(line))
            if len(records) >= args.limit:
                break

    results, errors = [], []
    for index, record in enumerate(records, start=1):
        try:
            prediction = await analyze_with_groq(record["resume_text"], record["job_description"])
            labels = record["labels"]
            matched_metrics = f1(labels["matched_skills"], prediction.matched_skills)
            missing_metrics = f1(labels["missing_skills"], prediction.missing_skills)
            expected_score = labels.get("overall_match_score")
            results.append({
                "id": record["id"],
                "matched_precision": matched_metrics[0], "matched_recall": matched_metrics[1], "matched_f1": matched_metrics[2],
                "missing_precision": missing_metrics[0], "missing_recall": missing_metrics[1], "missing_f1": missing_metrics[2],
                "score_absolute_error": abs(prediction.overall_match_score - expected_score) if expected_score is not None else None,
            })
            print(f"[{index}/{len(records)}] {record['id']} complete")
        except GapAnalysisError as exc:
            errors.append({"id": record["id"], "error": str(exc)})
            print(f"[{index}/{len(records)}] {record['id']} failed: {exc}")

    def avg(key: str) -> float | None:
        values = [item[key] for item in results if item[key] is not None]
        return round(mean(values), 4) if values else None

    report = {
        "records_requested": len(records), "records_completed": len(results), "errors": errors,
        "metrics": {
            "matched_precision": avg("matched_precision"), "matched_recall": avg("matched_recall"), "matched_f1": avg("matched_f1"),
            "missing_precision": avg("missing_precision"), "missing_recall": avg("missing_recall"), "missing_f1": avg("missing_f1"),
            "mean_score_absolute_error": avg("score_absolute_error"),
        },
        "per_record": results,
        "note": "Source skill labels are heuristic. Treat results as a benchmark signal, not ground truth.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2))


if __name__ == "__main__":
    asyncio.run(main())
