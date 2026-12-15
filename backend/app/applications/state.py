"""Per-case application state: status, answers and the questions asked so far."""

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.core import db


class AppStatus(str, Enum):
    open = "open"
    in_progress = "in_progress"
    needs_info = "needs_info"
    completed = "completed"
    pending_determination = "pending_determination"
    accepted = "accepted"
    denied = "denied"
    archived = "archived"


class AppQuestion(BaseModel):
    """A single question shown one-by-one on the frontend.

    The top-level fields (``field_id``, ``text``, ``type``, ``required``, ``options``,
    ``why_this_matters``) are the intake ``QuestionField`` shape, so the frontend renders
    these directly with no adapter. The remaining fields are backend-only metadata used to
    translate the user's answer back into concrete PDF values at fill time (and, later, to
    feed the specialist layer).
    """

    field_id: str
    text: str
    type: str = "short_text"
    required: bool = True
    options: list[str] = Field(default_factory=list)
    why_this_matters: str = ""
    helper_link: Optional[dict[str, str]] = None
    standalone: bool = False

    # backend-only
    form_id: str = ""
    fields: list[str] = Field(default_factory=list)
    option_values: dict[str, str] = Field(default_factory=dict)  # option label -> raw PDF value
    interpret: bool = False

    # Questions sharing a ``group_id`` are one screen: a group asks for one real-world
    # fact and each of its inputs fills different boxes, so they are answered together.
    group_id: str = ""
    group_prompt: str = ""
    input: str = ""
    option_fields: dict[str, list[str]] = Field(default_factory=dict)
    # A "if yes, ..." follow-up: only shown once an earlier answer satisfies this, e.g.
    # `past_ihss.received_ihss_before == "Yes"`. Conditions the profile can settle are
    # applied here instead, and the group never reaches the frontend at all.
    ask_when: str = ""


ApplicationStage = Literal["update_information", "gather_documents", "review_forms", "follow_up"]


class ApplicationState(BaseModel):
    case_id: str
    program: str
    status: AppStatus = AppStatus.open
    renewal_record_id: str | None = None
    pre_archive_status: AppStatus | None = None
    stage: ApplicationStage = "gather_documents"
    ready_documents: list[str] = Field(default_factory=list)
    completed_follow_ups: list[str] = Field(default_factory=list)
    answers: dict[str, Any] = Field(default_factory=dict)
    questions: list[AppQuestion] = Field(default_factory=list)
    # A sealed-SSN form field -> its sealed_ssns subject, frozen when the form is rendered, so a
    # later roster reorder cannot reattach a member's SSN to a different member (resolve by id,
    # not by live position).
    sealed_ssn_subjects: dict[str, str] = Field(default_factory=dict)


_store = db.JsonStore("applications", keys=("case_id", "program"))


def _slug(program: str) -> str:
    return program.lower().replace(" ", "_").replace("/", "_")


def save_app_state(state: ApplicationState, *, transaction=None) -> None:
    _store.put((state.case_id, _slug(state.program)), state.model_dump_json(), transaction=transaction)


def get_app_state(case_id: str, program: str, *, transaction=None) -> Optional[ApplicationState]:
    doc = _store.get((case_id, _slug(program)), transaction=transaction)
    return ApplicationState.model_validate(doc) if doc else None


def list_app_states(case_id: str) -> list[ApplicationState]:
    return [ApplicationState.model_validate(doc) for doc in _store.list(case_id)]
