"""API request/response models."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.llm_schemas import CompanySize


class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8)
    role: Literal["candidate", "company"]
    name: str = Field(min_length=1, description="Your name, or the company name for company accounts")


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    role: str
    name: str


class PreferencesIn(BaseModel):
    locations: list[str] = []
    remote_preference: Literal["any", "onsite", "hybrid", "remote"] = "any"
    min_salary: float | None = Field(None, description="Minimum yearly salary in the job's currency")
    salary_currency: str | None = None
    company_sizes: list[CompanySize] = []
    industries: list[str] = []
    tech_interests: list[str] = []


class CandidateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    error: str | None
    full_name: str | None
    email: str | None
    filename: str | None
    profile: dict
    preferences: dict
    updated_at: datetime


class UploadResult(BaseModel):
    candidate_id: int
    filename: str
    status: str
    error: str | None = None


class CompanyProfileIn(BaseModel):
    name: str | None = None
    description: str = Field(min_length=20, description="About the company: culture, tech stack, benefits...")


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    profile: dict
    status: str


class JobIn(BaseModel):
    title: str = Field(min_length=2)
    description: str = Field(min_length=50)
    is_open: bool = True


class JobPatch(BaseModel):
    title: str | None = None
    description: str | None = Field(None, min_length=50)
    is_open: bool | None = None


class JobOut(BaseModel):
    id: int
    company_id: int
    company_name: str
    title: str
    description: str
    status: str
    error: str | None
    is_open: bool
    requirements: dict
    created_at: datetime


class DecisionIn(BaseModel):
    status: Literal["shortlisted", "interview", "rejected", "hired"]
    note: str | None = None


class ChatIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class CompareIn(BaseModel):
    company_ids: list[int] = Field(min_length=2, max_length=5)


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    message: str
    payload: dict
    is_read: bool
    created_at: datetime


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    actor_user_id: int | None
    action: str
    entity_type: str
    entity_id: int | None
    details: dict
    created_at: datetime
