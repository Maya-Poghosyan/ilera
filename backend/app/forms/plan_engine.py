"""Form-need determination: a pure function over the authored FormPlan and a CaseProfile.

No LLM, no network. It runs each line item's gate with the same evaluator eligibility uses
(app/eligibility/rules.py) and returns the forms, documents and next steps that apply.

Gate semantics:
  - No gate            -> always included.
  - Gate, all facts known and rule true  -> included.
  - Gate, rule false OR any fact unknown -> excluded.
This never drops an always-required item (those carry no gate) and never adds a gated item
we cannot justify from known facts.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.cases.models import CaseProfile, Citation
from app.eligibility.facts import known_fact
from app.eligibility.rules import evaluate_rule
from app.forms.plan import FormPlan, Gated
from app.forms.plan_loader import get_form_plan


class FormPlanResult(BaseModel):
    program_id: str
    plan_version: str
    applies: bool
    form_ids: list[str] = Field(default_factory=list)
    documents: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)


def _gate_passes(profile: CaseProfile, rule: str | None, facts: list[str]) -> bool:
    if rule is None:
        return True
    values: dict[str, object] = {}
    for path in facts:
        available, value = known_fact(profile, path)
        if not available:
            return False  # a gate we cannot evaluate does not pass
        values[path] = value
    try:
        return evaluate_rule(rule, values)
    except (ValueError, TypeError, KeyError):
        return False


def _included(profile: CaseProfile, item: Gated) -> bool:
    return _gate_passes(profile, item.when, item.facts)


def determine_forms(profile: CaseProfile, program_id: str) -> FormPlanResult | None:
    """The forms, documents and next steps for a program given a profile, or None when no
    plan is authored for the program yet."""
    plan: FormPlan | None = get_form_plan(program_id)
    if plan is None:
        return None
    applies = _gate_passes(profile, plan.applies_when, plan.applies_facts)
    return FormPlanResult(
        program_id=plan.program_id,
        plan_version=plan.plan_version,
        applies=applies,
        form_ids=[f.form_id for f in plan.forms if _included(profile, f)],
        documents=[d.doc_id for d in plan.documents if _included(profile, d)],
        next_steps=[s.text for s in plan.next_steps if _included(profile, s)],
        citations=list(plan.citations),
    )
