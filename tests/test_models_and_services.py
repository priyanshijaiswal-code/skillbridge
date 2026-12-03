"""Tests for Pydantic models, Groq JSON extraction, and PDF parsing."""
from pathlib import Path

import pytest
from fastapi import HTTPException
from fpdf import FPDF
from pydantic import ValidationError

from app.groq_service import _extract_json_dict
from app.models import GapAnalysisResult, ScoreBreakdown
from app.pdf_service import extract_resume_text


def test_gap_analysis_result_validates_score_sum():
    valid = GapAnalysisResult(
        matched_skills=["Python"],
        missing_skills=["Kubernetes"],
        weak_skills=[],
        overall_match_score=65,
        score_breakdown=ScoreBreakdown(
            required_skills_points=50,
            preferred_skills_points=10,
            experience_depth_points=5,
        ),
        improvement_suggestions=["Deploy an app with Kubernetes."],
    )
    assert valid.overall_match_score == 65

    with pytest.raises(ValidationError):
        GapAnalysisResult(
            matched_skills=["Python"],
            missing_skills=[],
            weak_skills=[],
            overall_match_score=99,
            score_breakdown=ScoreBreakdown(
                required_skills_points=50,
                preferred_skills_points=10,
                experience_depth_points=5,
            ),
            improvement_suggestions=[],
        )


def test_extract_json_dict_strips_markdown_fences():
    raw = '```json\n{"matched_skills": ["Python"], "overall_match_score": 80}\n```'
    assert _extract_json_dict(raw) == {"matched_skills": ["Python"], "overall_match_score": 80}


def test_extract_resume_text_rejects_non_pdf_and_parses_valid_pdf():
    with pytest.raises(HTTPException) as exc_info:
        extract_resume_text(b"not a pdf at all")
    assert exc_info.value.status_code == 422

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, "Python FastAPI Engineer with 5 years PostgreSQL experience")
    pdf_bytes = bytes(pdf.output())

    extracted = extract_resume_text(pdf_bytes)
    assert "Python FastAPI Engineer" in extracted

    sample_pdf = Path(__file__).resolve().parents[1] / "test_pdfs" / "test_01.pdf"
    if sample_pdf.exists():
        assert "Aarav Mehta" in extract_resume_text(sample_pdf.read_bytes())
