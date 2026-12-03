"""Structured-output schemas the LLM must fill. Used by both the Claude provider and the offline mock."""
from typing import Literal

from pydantic import BaseModel, Field

Seniority = Literal["intern", "junior", "mid", "senior", "lead", "principal"]
RemotePolicy = Literal["onsite", "hybrid", "remote", "unspecified"]
CompanySize = Literal["startup", "small", "mid", "large", "enterprise", "unknown"]
Recommendation = Literal["strong_yes", "yes", "maybe", "no"]


class RoleEntry(BaseModel):
    title: str
    company: str
    years: float | None = Field(description="Duration in years, if stated or computable")
    highlights: list[str] = Field(description="Key achievements / technologies, max 4")


class ResumeProfile(BaseModel):
    headline: str = Field(description="One-line professional headline, e.g. 'Backend engineer, 5 yrs, fintech'")
    summary: str = Field(description="2-3 sentence factual summary")
    skills: list[str] = Field(description="Technical and professional skills, lowercase canonical names")
    total_experience_years: float
    roles: list[RoleEntry]
    education: list[str]
    certifications: list[str]
    location: str | None
    notice_period_days: int | None = Field(description="0 for immediate joiners; null if not stated")
    domains: list[str] = Field(description="Industry domains, e.g. fintech, healthcare, e-commerce")
    seniority: Seniority
    red_flags: list[str] = Field(
        description="Verifiable concerns only: contradictory dates, keyword stuffing, implausible claims. "
                    "Never include protected attributes (age, gender, religion, etc.) or career gaps alone."
    )


class JobRequirements(BaseModel):
    title: str
    seniority: Seniority
    required_skills: list[str] = Field(description="Must-have skills, lowercase canonical names")
    nice_to_have_skills: list[str]
    min_experience_years: float | None
    max_experience_years: float | None
    location: str | None
    remote_policy: RemotePolicy
    salary_min: float | None
    salary_max: float | None
    salary_currency: str | None = Field(description="e.g. INR, USD; null if not stated")
    salary_period: Literal["year", "month", "hour", "unspecified"]
    domain: str | None
    responsibilities: list[str] = Field(description="Main responsibilities, max 6, short phrases")
    summary: str


class CompanyProfile(BaseModel):
    industry: str
    size: CompanySize
    tech_stack: list[str]
    culture: list[str] = Field(description="Culture/values keywords, e.g. 'ownership', 'work-life balance'")
    locations: list[str]
    remote_policy: RemotePolicy
    benefits: list[str]
    summary: str


class Evidence(BaseModel):
    claim: str = Field(description="What this evidence supports or contradicts")
    quote: str = Field(description="Short verbatim quote from the source document")


class MatchAssessment(BaseModel):
    score: int = Field(description="Overall fit 0-100")
    recommendation: Recommendation
    strengths: list[str]
    gaps: list[str] = Field(description="Missing or weak requirements (or skills the candidate should learn)")
    evidence: list[Evidence]
    summary: str = Field(description="2-3 sentence explanation of the score")


class InterviewQuestion(BaseModel):
    question: str
    probes: str = Field(description="Which claim or gap this question verifies")
    good_answer_signals: list[str]


class InterviewKit(BaseModel):
    focus_areas: list[str]
    questions: list[InterviewQuestion]


class TailoringSuggestion(BaseModel):
    section: str
    suggestion: str
    reason: str


class TailoringPlan(BaseModel):
    overall_advice: str
    keywords_to_add_if_true: list[str] = Field(
        description="JD keywords the candidate should add ONLY if they genuinely have the experience"
    )
    suggestions: list[TailoringSuggestion]
    missing_requirements: list[str] = Field(description="Requirements the resume does not show at all")


class CompanyComparisonRow(BaseModel):
    company: str
    fit_score: int = Field(description="0-100 fit for this candidate")
    pros: list[str]
    cons: list[str]


class CompanyComparison(BaseModel):
    rows: list[CompanyComparisonRow]
    recommendation: str


class CandidateSearchPlan(BaseModel):
    """A recruiter's natural-language question turned into retrieval query + hard filters."""

    semantic_query: str = Field(description="Rewritten query for semantic search over resumes")
    required_skills: list[str]
    min_experience_years: float | None
    max_experience_years: float | None
    location: str | None
    max_notice_period_days: int | None
