#!/usr/bin/env python3
"""Generate a pre-filled human-review label template for one SkillBridge analysis.

Usage
-----
  # By specific UUID:
  python scripts/generate_review_template.py --analysis-id <UUID>

  # Most recent analysis in the database:
  python scripts/generate_review_template.py --latest

The completed template is written to  data/evaluations/<analysis_id>.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── ensure project root is importable ─────────────────────────────────────────
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402


# ── database helpers ───────────────────────────────────────────────────────────

def _pg_url(url: str) -> str:
    """Strip asyncpg driver prefix so plain asyncpg can use the URL."""
    return url.replace("postgresql+asyncpg://", "postgresql://")


async def _fetch(analysis_id: str | None) -> dict:
    try:
        import asyncpg
    except ImportError:
        sys.exit("asyncpg is required: pip install asyncpg")

    conn = await asyncpg.connect(_pg_url(settings.database_url))
    try:
        if analysis_id:
            row = await conn.fetchrow(
                "SELECT id, resume_filename, job_description, result_json, created_at "
                "FROM analyses WHERE id = $1::uuid",
                analysis_id,
            )
        else:
            row = await conn.fetchrow(
                "SELECT id, resume_filename, job_description, result_json, created_at "
                "FROM analyses ORDER BY created_at DESC LIMIT 1"
            )
    finally:
        await conn.close()

    if row is None:
        sys.exit("No analysis found in the database.")
    return dict(row)


# ── template builder ───────────────────────────────────────────────────────────

def _build(row: dict) -> dict:
    result: dict = (
        json.loads(row["result_json"])
        if isinstance(row["result_json"], str)
        else row["result_json"]
    )
    jd: str = row["job_description"]
    breakdown = result.get("score_breakdown") or {}

    return {
        "schema_version": "1.0",
        "analysis_id": str(row["id"]),
        "reviewer": "",
        "reviewed_at": "",
        "resume_filename": row["resume_filename"],
        "job_description_snippet": jd[:400] + ("…" if len(jd) > 400 else ""),
        "ai_created_at": row["created_at"].isoformat(),

        "score_assessment": {
            "ai_score": result.get("overall_match_score"),
            "ai_score_breakdown": {
                "required_skills_points": breakdown.get("required_skills_points"),
                "preferred_skills_points": breakdown.get("preferred_skills_points"),
                "experience_depth_points": breakdown.get("experience_depth_points"),
            },
            "human_score": None,
            "verdict": "correct | too_high | too_low",
            "delta_points": None,
            "notes": "",
        },

        "matched_skills_review": {
            "ai_matched": result.get("matched_skills", []),
            "false_positives": [],
            "missed_true_positives": [],
            "precision_rating": None,
            "notes": "",
        },

        "missing_skills_review": {
            "ai_missing": result.get("missing_skills", []),
            "false_negatives": [],
            "irrelevant_entries": [],
            "recall_rating": None,
            "notes": "",
        },

        "weak_skills_review": {
            "ai_weak": result.get("weak_skills", []),
            "incorrectly_classified": [],
            "missed_weak_skills": [],
            "reasoning_quality": None,
            "notes": "",
        },

        "suggestions_review": {
            "ai_suggestions": result.get("improvement_suggestions", []),
            "actionability_rating": None,
            "specificity_rating": None,
            "notes": "",
        },

        "overall_quality": {
            "rating": None,
            "usable_for_training": True,
            "labels": [],
            "notes": "",
        },
    }


# ── entry point ────────────────────────────────────────────────────────────────

async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a pre-filled SkillBridge human-review template."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--analysis-id", metavar="UUID",
        help="UUID of the analysis to review.",
    )
    group.add_argument(
        "--latest", action="store_true",
        help="Use the most recently created analysis.",
    )
    args = parser.parse_args()

    row = await _fetch(None if args.latest else args.analysis_id)
    template = _build(row)

    out_dir = ROOT / "data" / "evaluations"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{template['analysis_id']}.json"
    out_file.write_text(json.dumps(template, indent=2, default=str), encoding="utf-8")
    print(f"✓  Review template written → {out_file.relative_to(ROOT)}")
    print(f"   Analysis ID : {template['analysis_id']}")
    print(f"   AI score    : {template['score_assessment']['ai_score']}")


if __name__ == "__main__":
    asyncio.run(main())
