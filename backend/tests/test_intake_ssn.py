"""Intake SSN sealing: plaintext is encrypted out of answers and never persisted."""

from contextlib import contextmanager

import pytest
from cryptography.fernet import Fernet

from app.cases.models import CaseProfile
from app.core import field_crypto
from app.intake.ssn import normalize_ssn, seal_answer_ssns


@pytest.fixture
def fake_vault(monkeypatch):
    key = Fernet.generate_key().decode()

    @contextmanager
    def _vault():
        class _Client:
            def get_secret(self, name, version=None):
                return type("S", (), {"value": key, "properties": type("P", (), {"version": "v1"})()})()
        yield _Client()

    monkeypatch.setattr(field_crypto, "_vault", _vault)


def test_normalize_ssn():
    assert normalize_ssn("123-45-6789") == "123456789"
    assert normalize_ssn("123 45 6789") == "123456789"
    assert normalize_ssn("12345") is None
    assert normalize_ssn("") is None


def test_seal_removes_plaintext_and_seals(fake_vault):
    profile = CaseProfile(id="t")
    answers = {"recipient.ssn": "123-45-6789", "caregiver.ssn": "987654321", "recipient.email": "a@b.co"}
    cleaned = seal_answer_ssns(answers, profile)

    # SSN keys are gone from the answers that get persisted; other answers remain.
    assert "recipient.ssn" not in cleaned and "caregiver.ssn" not in cleaned
    assert cleaned["recipient.email"] == "a@b.co"
    # Sealed, decryptable, and never plaintext in the stored profile.
    assert set(profile.sealed_ssns) == {"recipient", "caregiver"}
    assert field_crypto.decrypt_field(profile.sealed_ssns["recipient"]) == "123456789"
    assert "123-45-6789" not in profile.model_dump_json()
    assert "123456789" not in profile.model_dump_json()


def test_blank_or_malformed_ssn_is_dropped_not_sealed(fake_vault):
    profile = CaseProfile(id="t")
    cleaned = seal_answer_ssns({"recipient.ssn": "", "caregiver.ssn": "12"}, profile)
    assert "recipient.ssn" not in cleaned and "caregiver.ssn" not in cleaned
    assert profile.sealed_ssns == {}  # nothing valid to seal, nothing stored


def test_prune_orphan_household_ssns(fake_vault):
    """Sealed SSNs for members no longer in the roster are dropped; others are kept."""
    from app.intake.ssn import prune_orphan_household_ssns

    profile = CaseProfile(id="t")
    profile.sealed_ssns = {
        "recipient": field_crypto.encrypt_field("111111111"),
        "household:live": field_crypto.encrypt_field("222222222"),
        "household:gone": field_crypto.encrypt_field("333333333"),
    }
    profile.answers["household.members"] = [
        {"id": "live", "kind": "other"},  # only this household member remains
    ]
    prune_orphan_household_ssns(profile)
    assert set(profile.sealed_ssns) == {"recipient", "household:live"}  # orphan dropped, others kept


def test_deferred_ssn_at_form_fill_is_sealed_not_plaintext(fake_vault):
    """A deferred SSN supplied as a form-field answer seals, strips, and never persists raw."""
    from app.applications.ssn import seal_application_ssns
    from app.cases.models import CaseProfile

    sealed: dict[str, str] = {}
    answers = {"SOC 295 6": "123-45-6789", "SOC 295 47": "other"}
    stripped = seal_application_ssns(answers, sealed, CaseProfile(id="t"))

    assert "SOC 295 6" not in stripped and stripped["SOC 295 47"] == "other"
    assert field_crypto.decrypt_field(sealed["recipient"]) == "123456789"
    assert "123-45-6789" not in str(stripped) and "123456789" not in str(stripped)


def test_sealed_ssn_fills_form_field_and_defers_when_absent(fake_vault):
    """resolve_fields decrypts a sealed SSN at fill time, or defers to the user when absent."""
    from app.forms.filler import resolve_fields

    with_ssn = CaseProfile(id="t")
    with_ssn.sealed_ssns["recipient"] = field_crypto.encrypt_field("123456789")
    resolved = resolve_fields("soc-295", with_ssn)
    assert resolved["resolved"].get("SOC 295 6") == "123456789"

    without = CaseProfile(id="t2")
    r2 = resolve_fields("soc-295", without)
    assert "SOC 295 6" not in r2["resolved"]
    assert any(x["field"] == "SOC 295 6" for x in r2["needs_user_input"])


def test_household_member_ssn_is_sealed_by_id_and_fills_roster(fake_vault):
    """A roster member's SSN seals to household:<id> and fills that member's roster SSN field."""
    from app.applications.ssn import seal_application_ssns
    from app.forms.filler import resolve_fields

    profile = CaseProfile(id="t")
    profile.answers["household.members"] = [
        {"id": "r1", "kind": "recipient", "name": "", "date_of_birth": "", "relationship": "Self",
         "age": 70, "lives_with_recipient": True, "tax_link": "Neither", "employment_status": "Retired",
         "gross_monthly_income": 0, "income_sources": ["No income"], "income_other": "", "income_varies": "No"},
        {"id": "member-xyz", "kind": "other", "name": "Jane", "date_of_birth": "1990-01-01",
         "relationship": "Child", "age": 35, "lives_with_recipient": True, "tax_link": "Neither",
         "employment_status": "Not working", "gross_monthly_income": 0, "income_sources": ["No income"],
         "income_other": "", "income_varies": "No"},
    ]
    sealed: dict[str, str] = {}
    # In the real flow the subject is frozen at render; pass that binding.
    bound = {"SOC 295 59": "household:member-xyz"}
    stripped = seal_application_ssns({"SOC 295 59": "111-22-3333"}, sealed, profile, bound_subjects=bound)

    assert stripped == {}  # roster SSN field stripped
    assert list(sealed) == ["household:member-xyz"]  # keyed by the member's stable id
    assert "111-22-3333" not in str(stripped)

    profile.sealed_ssns.update(sealed)
    assert resolve_fields("soc-295", profile)["resolved"].get("SOC 295 59") == "111223333"


def test_member_ssn_uses_frozen_subject_despite_roster_reorder(fake_vault):
    """A frozen field->subject binding seals to the member the form showed, even if the roster
    reordered between render and submit (the fix for index-based misattribution)."""
    from app.applications.ssn import seal_application_ssns, sealed_ssn_subjects_for

    def other(mid, name):
        return {"id": mid, "kind": "other", "name": name, "date_of_birth": "", "relationship": "Child",
                "age": 35, "lives_with_recipient": True, "tax_link": "Neither", "employment_status": "Not working",
                "gross_monthly_income": 0, "income_sources": ["No income"], "income_other": "", "income_varies": "No"}

    recipient = {"id": "r1", "kind": "recipient", "name": "", "date_of_birth": "", "relationship": "Self",
                 "age": 70, "lives_with_recipient": True, "tax_link": "Neither", "employment_status": "Retired",
                 "gross_monthly_income": 0, "income_sources": ["No income"], "income_other": "", "income_varies": "No"}

    # Render: roster [Alice(a1), Bob(b1)]. Freeze bindings — field 59 -> household:a1, 66 -> household:b1.
    at_render = CaseProfile(id="t")
    at_render.answers["household.members"] = [recipient, other("a1", "Alice"), other("b1", "Bob")]
    frozen = sealed_ssn_subjects_for(["soc-295"], at_render)
    assert frozen["SOC 295 59"] == "household:a1" and frozen["SOC 295 66"] == "household:b1"

    # Submit: Alice removed, so roster is now [Bob] — index 1 would resolve to Bob. The frozen
    # binding must still send field 59's SSN to Alice (a1), not Bob.
    at_submit = CaseProfile(id="t")
    at_submit.answers["household.members"] = [recipient, other("b1", "Bob")]
    sealed: dict[str, str] = {}
    seal_application_ssns({"SOC 295 59": "111-22-3333"}, sealed, at_submit, bound_subjects=frozen)
    assert list(sealed) == ["household:a1"]  # Alice, per the frozen binding — not Bob


def test_unbound_member_ssn_is_dropped_not_misattributed(fake_vault):
    """A member-SSN field with no frozen binding is dropped unsealed, never resolved live."""
    from app.applications.ssn import seal_application_ssns

    profile = CaseProfile(id="t")
    profile.answers["household.members"] = [
        {"id": "r1", "kind": "recipient", "name": "", "date_of_birth": "", "relationship": "Self",
         "age": 70, "lives_with_recipient": True, "tax_link": "Neither", "employment_status": "Retired",
         "gross_monthly_income": 0, "income_sources": ["No income"], "income_other": "", "income_varies": "No"},
        {"id": "x", "kind": "other", "name": "X", "date_of_birth": "", "relationship": "Child", "age": 30,
         "lives_with_recipient": True, "tax_link": "Neither", "employment_status": "Not working",
         "gross_monthly_income": 0, "income_sources": ["No income"], "income_other": "", "income_varies": "No"},
    ]
    sealed: dict[str, str] = {}
    # No bound_subjects for the member field -> must NOT seal (no live positional fallback).
    stripped = seal_application_ssns({"SOC 295 59": "111-22-3333"}, sealed, profile, bound_subjects={})
    assert sealed == {}  # dropped, not sealed to a positionally-guessed member
    assert "111-22-3333" not in str(stripped)

    # A plain string subject (recipient) still seals without any binding — no ambiguity there.
    sealed2: dict[str, str] = {}
    seal_application_ssns({"SOC 295 6": "222-33-4444"}, sealed2, profile, bound_subjects={})
    assert list(sealed2) == ["recipient"]


def test_grouped_ssn_answers_seal_and_fill_caregiver_forms(fake_vault):
    """Grouped question ids (e.g. recipient_social_security_number.ssn, provider_personal.ssn,
    household_member_1.ssn) seal into sealed_ssns, strip plaintext, and autofill SOC-426A/SOC-426."""
    from app.applications.ssn import seal_application_ssns, sealed_ssn_subjects_for
    from app.forms.filler import resolve_fields

    profile = CaseProfile(id="t")
    profile.answers["household.members"] = [
        {"id": "r1", "kind": "recipient", "name": "", "date_of_birth": "", "relationship": "Self",
         "age": 70, "lives_with_recipient": True, "tax_link": "Neither", "employment_status": "Retired",
         "gross_monthly_income": 0, "income_sources": ["No income"], "income_other": "", "income_varies": "No"},
        {"id": "m1", "kind": "other", "name": "Jane", "date_of_birth": "1990-01-01",
         "relationship": "Child", "age": 35, "lives_with_recipient": True, "tax_link": "Neither",
         "employment_status": "Not working", "gross_monthly_income": 0, "income_sources": ["No income"],
         "income_other": "", "income_varies": "No"},
    ]
    bound = sealed_ssn_subjects_for(["soc-295", "soc-426a"], profile)
    sealed: dict[str, str] = {}
    cleaned = seal_application_ssns(
        {
            "recipient_social_security_number.ssn": "111-22-3333",
            "household_member_1.ssn": "444-55-6666",
            "provider_personal.ssn": "777-88-9999",
            "ihss_case_number.ihss_case_number": "CASE-1",
        },
        sealed,
        profile,
        bound_subjects=bound,
    )
    assert cleaned == {"ihss_case_number.ihss_case_number": "CASE-1"}
    assert field_crypto.decrypt_field(sealed["recipient"]) == "111223333"
    assert field_crypto.decrypt_field(sealed["household:m1"]) == "444556666"
    assert field_crypto.decrypt_field(sealed["caregiver"]) == "777889999"

    profile.sealed_ssns.update(sealed)
    assert resolve_fields("soc-426a", profile)["resolved"].get("pg1-8") == "777889999"
    assert resolve_fields("soc-426", profile)["resolved"].get("SOC 426 Pg 3 14") == "777889999"
