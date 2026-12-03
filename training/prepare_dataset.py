"""Create anonymized SkillBridge evaluation/training records from resume_data.csv.

This script never sends source rows to an external API. It deliberately excludes
addresses, links, locations, company names, and organization names from outputs.
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

DIRECT_IDENTIFIER_COLUMNS = {
    "address", "professional_company_names", "company_urls", "locations",
    "extra_curricular_organization_names", "extra_curricular_organization_links",
    "online_links",
}

EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
URL_PATTERN = re.compile(r"\b(?:https?://|www\.)\S+\b", re.IGNORECASE)
PHONE_PATTERN = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = value.replace("\ufeff", "")
    text = EMAIL_PATTERN.sub("[redacted email]", text)
    text = URL_PATTERN.sub("[redacted link]", text)
    text = PHONE_PATTERN.sub("[redacted phone]", text)
    return re.sub(r"\s+", " ", text).strip()


def split_skills(value: str | None) -> list[str]:
    """Handle list-like cells and comma, pipe, semicolon, and newline-separated cells."""
    text = clean_text(value)
    if not text:
        return []
    try:
        parsed = ast.literal_eval(text)
        if isinstance(parsed, (list, tuple, set)):
            parts = [str(item) for item in parsed]
        else:
            parts = [text]
    except (ValueError, SyntaxError):
        parts = re.split(r"[,;|\n]+", text)
    seen: set[str] = set()
    result: list[str] = []
    for part in parts:
        skill = clean_text(part).strip("'\"[]()")
        key = skill.casefold()
        if skill and key not in seen:
            seen.add(key)
            result.append(skill)
    return result


def numeric_score(value: str | None) -> int | None:
    match = re.search(r"\d+(?:\.\d+)?", value or "")
    if not match:
        return None
    score = float(match.group())
    if 0 <= score <= 1:
        score *= 100
    return max(0, min(100, round(score)))


def value(row: dict[str, str], name: str) -> str:
    return clean_text(row.get(name, ""))


def build_record(row: dict[str, str], source_row: int) -> dict[str, Any] | None:
    candidate_skills = split_skills(value(row, "skills"))
    required_skills = split_skills(value(row, "skills_required"))
    related_skills = split_skills(value(row, "related_skils_in_job"))
    required = required_skills or related_skills
    job_title = value(row, "job_position_name") or value(row, "ï»¿job_position_name")

    resume_parts = [
        ("Career objective", value(row, "career_objective")),
        ("Skills", ", ".join(candidate_skills)),
        ("Degrees", value(row, "degree_names")),
        ("Fields of study", value(row, "major_field_of_studies")),
        ("Previous positions", value(row, "positions")),
        ("Experience", value(row, "responsibilities")),
        ("Certifications", ", ".join(split_skills(value(row, "certification_skills")))),
        ("Languages", ", ".join(split_skills(value(row, "languages")))),
    ]
    jd_parts = [
        ("Target role", job_title),
        ("Education requirements", value(row, "educationaL_requirements")),
        ("Experience requirements", value(row, "experiencere_requirement")),
        ("Responsibilities", value(row, "responsibilities.1")),
        ("Required skills", ", ".join(required)),
    ]
    resume_text = "\n".join(f"{label}: {content}" for label, content in resume_parts if content)
    job_description = "\n".join(f"{label}: {content}" for label, content in jd_parts if content)
    if len(resume_text) < 40 or len(job_description) < 20:
        return None

    candidate_index = {skill.casefold(): skill for skill in candidate_skills}
    matched = [candidate_index[skill.casefold()] for skill in required if skill.casefold() in candidate_index]
    missing = [skill for skill in required if skill.casefold() not in candidate_index]
    # The source contains no evidence-quality labels, so weak skills must not be fabricated.
    return {
        "id": f"kaggle_{source_row:06d}",
        "resume_text": resume_text,
        "job_description": job_description,
        "labels": {
            "matched_skills": matched,
            "missing_skills": missing,
            "weak_skills": [],
            "overall_match_score": numeric_score(value(row, "matched_score")),
        },
        "metadata": {"source": "resume_data.csv", "source_row": source_row},
    }


def split_for(record_id: str) -> str:
    bucket = int(hashlib.sha256(record_id.encode()).hexdigest(), 16) % 100
    return "train" if bucket < 80 else "validation" if bucket < 90 else "test"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--limit", type=int, default=0, help="Optional maximum accepted rows for a quick test.")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {name: (args.output_dir / f"{name}.jsonl").open("w", encoding="utf-8") for name in ("train", "validation", "test")}
    counts: Counter[str] = Counter()
    skipped = 0
    try:
        with args.input.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            for row_number, row in enumerate(reader, start=2):
                record = build_record(row, row_number)
                if record is None:
                    skipped += 1
                    continue
                split = split_for(record["id"])
                outputs[split].write(json.dumps(record, ensure_ascii=False) + "\n")
                counts[split] += 1
                if args.limit and sum(counts.values()) >= args.limit:
                    break
    finally:
        for output in outputs.values():
            output.close()
    summary = {"accepted": sum(counts.values()), "skipped": skipped, "splits": dict(counts), "excluded_columns": sorted(DIRECT_IDENTIFIER_COLUMNS)}
    (args.output_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
