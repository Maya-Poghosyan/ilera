from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.eligibility.fact_models import FactMetadata
from app.eligibility.resolution_models import ResolutionState


class CareRecipient(BaseModel):
    name: str = ""  # first and last together, for prose
    first_name: str = ""
    last_name: str = ""
    date_of_birth: str = ""  # ISO date (YYYY-MM-DD)
    age: Optional[int] = None
    us_citizen: Optional[bool] = None
    gender: str = ""
    state: str = "CA"
    street_address: str = ""
    city: str = ""
    county: str = ""
    zip_code: str = ""
    phone: str = ""
    email: str = ""
    conditions: list[str] = Field(default_factory=list)
    veteran: bool = False
    living_setting: Literal[
        "", "Own home", "Family member's home",
        "Assisted living or a licensed residential care setting",
        "Nursing home or skilled nursing facility", "Hospital",
        "Rehabilitation facility", "Group home", "Other",
    ] = ""
    health_coverage: list[str] = Field(default_factory=list)
    medicaid_status: Literal["", "Enrolled now", "Application pending", "Previously denied", "Has not applied"] = ""
    insurance: Literal["medi-cal", "medicare", "private", "none", "unknown"] = "unknown"
    current_benefits: list[str] = Field(default_factory=list)
    care_needs: list[str] = Field(default_factory=list)
    income_sources: list[str] = Field(default_factory=list)
    gross_monthly_income: Optional[float] = None
    employment_status: str = ""


class Caregiver(BaseModel):
    income_sources: list[str] = Field(default_factory=list)
    gross_monthly_income: Optional[float] = None
    date_of_birth: str = ""
    age: Optional[int] = None
    gender: str = ""
    us_citizen: Optional[bool] = None
    name: str = ""  # first and last together, for prose
    first_name: str = ""
    last_name: str = ""
    relationship: str = ""
    employment_status: str = ""
    hours_per_week: Optional[int] = None
    phone: str = ""
    email: str = ""
    address: str = ""  # state and ZIP, as the eligibility agents have always read it
    street_address: str = ""
    city: str = ""
    state: str = "CA"
    county: str = ""
    zip_code: str = ""


class Household(BaseModel):
    reported_income_monthly: Optional[float] = None  # sum of reported resident income, not program-countable income
    size: Optional[int] = None
    income_monthly: Optional[float] = None
    income_monthly_range: str = ""  # reported bucket, never an invented exact amount


# Five-level eligibility match scale produced by each specialist.
MatchLevel = Literal["none", "low", "medium", "likely", "very_likely"]

# Lifecycle of a case's eligibility run.
EligibilityStatus = Literal["idle", "processing", "complete", "error"]


class SpecialistFinding(BaseModel):
    """A single specialist's complete eligibility determination for its program."""

    program: str = ""
    doc_key: str = ""
    match_level: MatchLevel = "none"
    notes: list[str] = Field(default_factory=list)  # a few notes explaining the determination
    cross_programs: list[str] = Field(default_factory=list)  # peers flagged for cross-eligibility
    citations: list[str] = Field(default_factory=list)  # "Title (page) — URL" strings
    complete: bool = False
    updated_at: str = ""


class CaseProfile(BaseModel):
    """The shared spine of the app. Every agent reads and writes this object."""

    id: str
    care_recipient: CareRecipient = Field(default_factory=CareRecipient)
    caregiver: Caregiver = Field(default_factory=Caregiver)
    household: Household = Field(default_factory=Household)
    # Raw structured intake answers keyed by the schema's field_id (e.g.
    # "recipient.adl_needs"). This is the canonical record of what the user
    # entered; the typed fields above are projected from it via intake.mapping.
    answers: dict[str, Any] = Field(default_factory=dict)
    # Answers to application form questions, keyed by question id. Group ids name the same fact on
    # every form, so an answer given on one program's application prefills the others.
    application_answers: dict[str, Any] = Field(default_factory=dict)
    # SSNs sealed with app.core.field_crypto, keyed by subject ("recipient", "caregiver", and
    # later "household:<id>"). Only ciphertext envelopes are stored — never plaintext — and this
    # field is deliberately kept out of logs. Decrypted only at form-fill time.
    sealed_ssns: dict[str, str] = Field(default_factory=dict)
    resolution: ResolutionState = Field(default_factory=ResolutionState)
    fact_revision: int = 0
    fact_metadata: dict[str, FactMetadata] = Field(default_factory=dict)
    followups: dict[str, str] = Field(default_factory=dict)
    eligibility: dict[str, "EligibilityResult"] = Field(default_factory=dict)

    # --- Eligibility orchestration ---------------------------------------
    eligibility_status: EligibilityStatus = "idle"
    eligibility_error: str = ""
    eligibility_started_at: str = ""
    eligibility_completed_at: str = ""
    # Specialist findings keyed by doc_key (ihss, medical, medicare, pfl, va, tax).
    findings: dict[str, SpecialistFinding] = Field(default_factory=dict)
    # The synthesized, human-facing application strategy.
    strategy: str = ""
    strategy_complete: bool = False

    @model_validator(mode="after")
    def _error_only_when_failed(self) -> "CaseProfile":
        if bool(self.eligibility_error) != (self.eligibility_status == "error"):
            raise ValueError("eligibility_error is set exactly when eligibility_status is 'error'")
        return self


class FollowupQuestion(BaseModel):
    program: str
    id: str
    prompt: str
    type: Literal["short_text", "long_text", "select", "multiselect", "boolean"] = "short_text"
    options: list[str] = Field(default_factory=list)
    why: str = ""


class Citation(BaseModel):
    """A reference to an official source document backing an agent's reasoning."""

    document_id: str = ""
    title: str = ""
    source_url: str = ""
    page: str = ""
    program: str = ""


class InteractionNote(BaseModel):
    """A cross-program eligibility interaction, grounded in inter-eligibility advising docs."""

    note: str = ""
    programs: list[str] = Field(default_factory=list)
    action: str = ""  # recommended sequencing / next step, if any
    citations: list[Citation] = Field(default_factory=list)


class EligibilityResult(BaseModel):
    program: str
    confidence: float = 0.0  # 0..1
    status: Literal["likely", "possible", "unlikely", "needs_info"] = "needs_info"
    match_level: MatchLevel = "none"  # the specialist's five-level determination
    rationale: str = ""
    roadblocks: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    followups: list[FollowupQuestion] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)


class FormReadiness(BaseModel):
    """What a caregiver needs to gather before completing a program's forms.

    Built from data the eligibility pass already produced — it does NOT run the LLM or
    the Durable pipeline again. It aggregates, per program:
      - `required_documents` / `missing_info` the specialist surfaced, and
      - `withheld_fields`: info intake deliberately defers (SSN, exact bank figures,
        physician contact, member numbers, signatures, …) that forms will ask for.

    This is the bridge from the pre-signup eligibility summary to the later forms flow:
    the caregiver can start assembling documents immediately, and the forms step begins
    from a known checklist instead of re-deriving it.
    """

    program: str = ""
    match_level: MatchLevel = "none"
    # Documents the specialist said this program's application needs.
    required_documents: list[str] = Field(default_factory=list)
    # Profile gaps the specialist flagged as decision-relevant.
    missing_info: list[str] = Field(default_factory=list)
    # Concrete next actions for the caregiver (from the specialist).
    next_steps: list[str] = Field(default_factory=list)
    # Sensitive fields intake defers on purpose; forms will need them later.
    withheld_fields: list[str] = Field(default_factory=list)


CaseProfile.model_rebuild()
