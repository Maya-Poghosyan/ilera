"""Form-need determination models — the authored, gated description of the packet a
program requires, separate from whether the applicant qualifies.

A `FormPlan` is to forms what a `ProgramPolicy` is to eligibility: authored reference data,
one per program, versioned by `plan_version`, committed as JSON under data/form_plans/.

Each line item (form, document, next step) may carry a `when` gate written in the same
small rule language eligibility criteria use (app/eligibility/rules.py), over the same
canonical `profile_path` facts (app/eligibility/facts.py). No gate means always included.

Determination reads this data and runs the gates as a pure function
(app/forms/plan_engine.py). It never calls a model. Research agents draft these plans for
human review; the runtime only reads the committed result.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, model_validator

from app.cases.models import Citation


class GateQuestion(BaseModel):
    """A question the program's application flow asks to collect a program-specific gate
    fact — one intake does not share. `fact` is the canonical profile path it writes."""

    fact: str
    text: str
    type: str = "short_text"
    options: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_question(self):
        from app.eligibility.facts import fact_registry

        if self.fact not in fact_registry():
            raise ValueError(f"GateQuestion.fact must be a canonical profile path: {self.fact}")
        if not self.text.strip():
            raise ValueError("GateQuestion.text must be nonempty")
        return self


class Gated(BaseModel):
    """A line item included only when its gate passes; no gate means always included.

    `when` is a boolean rule over `facts`; `when_description` is the plain-language reason,
    kept for authoring review and surfaced nowhere at runtime.

    `ask` collects a PROGRAM-SPECIFIC gate fact — one intake does not share — in the
    program's own question flow. It is never set for intake-shared facts, which are
    collected once at intake and never re-asked.
    """

    when: Optional[str] = None
    facts: list[str] = Field(default_factory=list)
    when_description: str = ""
    description: str = ""
    ask: list["GateQuestion"] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_gate(self):
        from app.eligibility.facts import fact_registry
        from app.eligibility.rules import validate_rule

        if self.when is None:
            if self.facts:
                raise ValueError("facts are only allowed with a `when` gate")
            return self
        if not self.facts:
            raise ValueError("A `when` gate must declare the facts it reads")
        if len(self.facts) != len(set(self.facts)) or any(f not in fact_registry() for f in self.facts):
            raise ValueError("Gate facts must be unique canonical persistent profile paths")
        validate_rule(self.when, self.facts)
        return self


class PlanForm(Gated):
    form_id: str

    @model_validator(mode="after")
    def validate_form(self):
        from app.forms.filler import pdf_path

        if not self.form_id.strip():
            raise ValueError("form_id must be nonempty")
        if pdf_path(self.form_id) is None:
            raise ValueError(f"form_id does not resolve to a shipped PDF template: {self.form_id}")
        return self


class PlanDocument(Gated):
    """A source document (ID, tax return, benefit letter) the applicant gathers, not a form."""

    doc_id: str

    @model_validator(mode="after")
    def validate_doc(self):
        if not self.doc_id.strip():
            raise ValueError("doc_id must be nonempty")
        return self


class PlanStep(Gated):
    """A concrete next action, including where the completed packet is submitted."""

    text: str

    @model_validator(mode="after")
    def validate_step(self):
        if not self.text.strip():
            raise ValueError("next-step text must be nonempty")
        return self


class FormPlan(BaseModel):
    """The authored form-determination model for one program."""

    program_id: str  # matches ProgramPolicy.program_id / the specialist doc_key, e.g. "ihss"
    program_name: str = ""
    plan_version: str = ""  # bump when the authored plan changes
    applies_when: Optional[str] = None  # program-level gate; replaces program_is_active()
    applies_facts: list[str] = Field(default_factory=list)
    forms: list[PlanForm] = Field(default_factory=list)
    documents: list[PlanDocument] = Field(default_factory=list)
    next_steps: list[PlanStep] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_structure(self):
        from app.eligibility.facts import fact_registry
        from app.eligibility.rules import validate_rule

        if not self.program_id.strip() or not self.plan_version.strip():
            raise ValueError("FormPlan requires program_id and plan_version")
        if self.applies_when is not None:
            if not self.applies_facts:
                raise ValueError("applies_when must declare applies_facts")
            if any(f not in fact_registry() for f in self.applies_facts):
                raise ValueError("applies_facts must be canonical persistent profile paths")
            validate_rule(self.applies_when, self.applies_facts)
        elif self.applies_facts:
            raise ValueError("applies_facts are only allowed with applies_when")
        form_ids = [f.form_id for f in self.forms]
        if len(form_ids) != len(set(form_ids)):
            raise ValueError("form_id values must be unique within a plan")
        # The contract: every gate fact is either shared by intake (collected once, never
        # re-asked) or program-specific with a question the plan declares to collect it.
        from app.forms.collectable_facts import intake_shared_facts
        shared = intake_shared_facts()
        asked = {q.fact for item in (*self.forms, *self.documents, *self.next_steps) for q in item.ask}
        unmet = self.fact_paths() - shared - asked
        if unmet:
            raise ValueError(
                "FormPlan gate facts are neither intake-shared nor asked by the plan "
                "(intake questions are never re-asked, so declare an `ask` for these): "
                + ", ".join(sorted(unmet))
            )
        return self

    def fact_paths(self) -> set[str]:
        """Every profile_path any gate reads — the facts determination depends on."""
        paths = set(self.applies_facts)
        for item in (*self.forms, *self.documents, *self.next_steps):
            paths.update(item.facts)
        return paths
