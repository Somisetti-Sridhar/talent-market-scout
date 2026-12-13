from typing import Literal, TypedDict

from pydantic import BaseModel, Field, model_validator


class HiringRequest(BaseModel):
    role: str = Field(default="", max_length=150)
    location: str = Field(default="", max_length=150)
    country: Literal["us", "gb", "in", "ca", "au"] = "us"
    currency: Literal["USD", "GBP", "INR", "CAD", "AUD"] = "USD"
    work_mode: Literal["remote", "onsite", "hybrid", "any"] = "any"
    seniority: str = Field(default="", max_length=100)


class SearchPlan(BaseModel):
    titles: list[str] = Field(min_length=1, max_length=3)
    location: str
    days: int = Field(default=30, ge=1, le=90)
    target: int = Field(default=30, ge=1, le=300)


class Posting(BaseModel):
    id: str
    title: str
    employer: str
    location: str
    url: str
    published: str = ""
    description: str = ""
    source: str
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    currency: str | None = None
    period: Literal["hour", "week", "fortnight", "month", "year"] | None = None
    salary_text: str = ""
    predicted_salary: bool = False
    date_basis: str = "publication date"
    retrieved_at: str = ""
    expires: str = ""
    application_url: str = ""
    work_mode: str = "unknown"

    @model_validator(mode="after")
    def valid_range(self):
        if self.salary_min is not None and self.salary_max is not None and self.salary_min > self.salary_max:
            raise ValueError("Reversed salary range")
        return self


class SkillEvidence(BaseModel):
    skill: str
    quote: str = Field(min_length=1)


class JobAnalysis(BaseModel):
    posting_id: str
    relevant: bool
    reason: str
    skills: list[SkillEvidence] = Field(default_factory=list)


class BatchAnalysis(BaseModel):
    jobs: list[JobAnalysis]


class Insight(BaseModel):
    finding: str
    confidence: Literal["High", "Medium", "Low"]
    postings: int = Field(ge=0)
    evidence_ids: list[str]


class Recommendations(BaseModel):
    job_title: str
    salary_band: str
    top_skills: list[str]


class Outlook(BaseModel):
    label: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str


class Brief(BaseModel):
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    hiring_outlook: Outlook
    metrics: dict
    run_notes: dict
    sources: list[dict]


class ScoutState(TypedDict, total=False):
    request: dict
    questions: list[dict]
    conversation: list[dict]
    plan: dict
    attempts: int
    postings: list[dict]
    analyses: list[dict]
    notes: list[str]
    searches: list[dict]
    brief: dict
    mode: str
