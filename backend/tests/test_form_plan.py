"""Form-need determination: authored FormPlan loads, and gates select items by facts."""

from app.cases.models import CaseProfile
from app.eligibility.facts import write_fact
from app.forms.plan_engine import determine_forms
from app.forms.plan_loader import get_form_plan, list_form_plans


def _profile() -> CaseProfile:
    return CaseProfile(id="test-case")


def test_authored_plans_load_and_validate():
    plans = {p.program_id: p for p in list_form_plans()}
    assert "ihss" in plans
    assert get_form_plan("ihss").program_id == "ihss"
    assert get_form_plan("does-not-exist") is None


def test_determine_forms_includes_gated_items_only_when_facts_support_them():
    p = _profile()
    write_fact(p, "care_recipient.state", "CA")
    write_fact(p, "care_recipient.care_needs", ["Bathing"])
    write_fact(p, "care_recipient.medicaid_status", "Enrolled now")
    write_fact(p, "caregiver.relationship", "Daughter")

    result = determine_forms(p, "ihss")
    assert result.applies is True
    # SOC 873 (care needs), SOC 426A (caregiver identified) gate in alongside the always form.
    assert result.form_ids == ["soc-295", "soc-873", "soc-426a"]
    assert "medi_cal_card" in result.documents
    assert "recipient_photo_id" in result.documents
    assert "caregiver_photo_id" in result.documents
    assert any("county IHSS office" in step for step in result.next_steps)


def test_determine_forms_includes_protective_supervision_and_paramedical_when_needed():
    p = _profile()
    write_fact(p, "care_recipient.state", "CA")
    write_fact(p, "care_recipient.care_needs", ["Supervision for safety", "Wound care"])
    write_fact(p, "caregiver.relationship", "Parent")

    result = determine_forms(p, "ihss")
    assert result.form_ids == ["soc-295", "soc-873", "soc-426a", "soc-821", "soc-825", "soc-321"]


def test_determine_forms_excludes_gated_items_when_facts_unknown():
    p = _profile()
    write_fact(p, "care_recipient.state", "CA")  # nothing else known

    result = determine_forms(p, "ihss")
    assert result.applies is True
    # Only the always-required form; gated forms/docs/steps drop when their facts are unknown.
    assert result.form_ids == ["soc-295"]
    assert "medi_cal_card" not in result.documents
    assert "caregiver_photo_id" not in result.documents
    assert "recipient_photo_id" in result.documents  # ungated, always gathered


def test_applies_gate_is_separate_from_which_forms():
    p = _profile()
    write_fact(p, "care_recipient.state", "NV")

    result = determine_forms(p, "ihss")
    assert result.applies is False  # out of state
    # Form determination still lists always-required forms; the route decides what to do with `applies`.
    assert result.form_ids == ["soc-295"]


def test_unknown_program_returns_none():
    assert determine_forms(_profile(), "no-such-program") is None


def test_plan_gating_on_uncollectable_fact_is_rejected():
    """A program-specific gate fact with no declared question fails to load: intake
    questions are never re-asked, so the plan must carry its own question."""
    import pytest
    from app.forms.collectable_facts import intake_shared_facts
    from app.forms.plan import FormPlan

    assert "care_recipient.gross_monthly_income" not in intake_shared_facts()
    with pytest.raises(ValueError, match="never re-asked"):
        FormPlan.model_validate({
            "program_id": "bad", "plan_version": "v1",
            "forms": [{
                "form_id": "soc-295",
                "when": "care_recipient.gross_monthly_income > 0",
                "facts": ["care_recipient.gross_monthly_income"],
            }],
        })


def test_program_specific_gate_fact_with_declared_question_loads():
    """The same program-specific gate fact is allowed when the plan declares the question
    that collects it, without touching intake."""
    from app.forms.plan import FormPlan

    plan = FormPlan.model_validate({
        "program_id": "ok", "plan_version": "v1",
        "forms": [{
            "form_id": "soc-295",
            "when": "care_recipient.gross_monthly_income > 0",
            "facts": ["care_recipient.gross_monthly_income"],
            "ask": [{"fact": "care_recipient.gross_monthly_income",
                     "text": "What is the recipient's gross monthly income?", "type": "number"}],
        }],
    })
    assert plan.forms[0].ask[0].fact == "care_recipient.gross_monthly_income"


def test_every_authored_plan_gate_fact_is_intake_shared_or_asked():
    from app.forms.collectable_facts import intake_shared_facts
    from app.forms.plan_loader import list_form_plans

    shared = intake_shared_facts()
    for plan in list_form_plans():
        asked = {q.fact for item in (*plan.forms, *plan.documents, *plan.next_steps) for q in item.ask}
        unmet = plan.fact_paths() - shared - asked
        assert not unmet, f"{plan.program_id} gates on facts neither intake-shared nor asked: {unmet}"
