"""Create a manually editable JSONL sample for human validation of heuristic labels."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/processed/test.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("data/review_queue/review_template.jsonl"))
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    if args.limit < 1:
        raise SystemExit("--limit must be at least 1")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with args.input.open(encoding="utf-8") as source, args.output.open("w", encoding="utf-8") as target:
        for line in source:
            if not line.strip():
                continue
            row = json.loads(line)
            item = {
                "id": row["id"],
                "resume_text": row["resume_text"],
                "job_description": row["job_description"],
                "heuristic_labels": row["labels"],
                "review": {
                    "matched_skills": [],
                    "missing_skills": [],
                    "weak_skills": [],
                    "overall_match_score": None,
                    "reviewer_notes": "",
                    "reviewed": False,
                },
            }
            target.write(json.dumps(item, ensure_ascii=False) + "\n")
            written += 1
            if written >= args.limit:
                break
    print(f"Created {written} review records at {args.output}")


if __name__ == "__main__":
    main()
