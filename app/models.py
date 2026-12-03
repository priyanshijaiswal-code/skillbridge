"""Pydantic request and response contracts for SkillBridge."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


# ── Auth models ──────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    user_id: str = Field(min_length=3, max_length=128, description="Unique username or email identifier")
    password: str = Field(min_length=6, max_length=128, description="Plaintext password")


class LoginRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    user_id: str


class UserResponse(BaseModel):
    user_id: str
    created_at: datetime


# ── Analysis models ──────────────────────────────────────────────────────────

class AnalyzeRequestMetadata(BaseModel):
    """Fields supplied alongside the multipart PDF upload."""

    job_description: str = Field(min_length=30, max_length=20_000)


class WeakSkill(BaseModel):
    skill: str = Field(min_length=1)
    reasoning: str = Field(min_length=1)


class ScoreBreakdown(BaseModel):
    """Component scores that must sum to overall_match_score."""

    required_skills_points: int = Field(ge=0, le=70)
    preferred_skills_points: int = Field(ge=0, le=20)
    experience_depth_points: int = Field(ge=0, le=10)


class GapAnalysisResult(BaseModel):
    matched_skills: list[str]
    missing_skills: list[str]
    weak_skills: list[WeakSkill]
    overall_match_score: int = Field(ge=0, le=100)
    # Optional so analyses stored before this field was added still deserialise.
    score_breakdown: ScoreBreakdown | None = None
    improvement_suggestions: list[str]

    @model_validator(mode="after")
    def validate_score_sum(self) -> "GapAnalysisResult":
        if self.score_breakdown is not None:
            expected_sum = (
                self.score_breakdown.required_skills_points
                + self.score_breakdown.preferred_skills_points
                + self.score_breakdown.experience_depth_points
            )
            if expected_sum != self.overall_match_score:
                raise ValueError(
                    f"Inconsistent score: overall_match_score ({self.overall_match_score}) "
                    f"does not equal the sum of score_breakdown components ({expected_sum})."
                )
        return self


class AnalyzeResponse(BaseModel):
    analysis_id: UUID
    resume_filename: str
    result: GapAnalysisResult


class HistoryItem(BaseModel):
    analysis_id: UUID
    resume_filename: str
    job_description: str
    result: GapAnalysisResult
    created_at: datetime


class HistoryResponse(BaseModel):
    user_id: str
    analyses: list[HistoryItem]


class DeleteResponse(BaseModel):
    """Returned by DELETE /history/{user_id}."""
    user_id: str
    deleted_count: int
    message: str


# ── Metrics ──────────────────────────────────────────────────────────────────

class SkillCount(BaseModel):
    skill: str
    count: int


class ScoreDistribution(BaseModel):
    low: int    # 0–24
    fair: int   # 25–49
    good: int   # 50–74
    strong: int  # 75–100


class MetricsResponse(BaseModel):
    total_analyses: int
    avg_score: float
    recent_count: int  # analyses created in the last 7 days
    score_distribution: ScoreDistribution
    top_missing_skills: list[SkillCount]
    top_matched_skills: list[SkillCount]
