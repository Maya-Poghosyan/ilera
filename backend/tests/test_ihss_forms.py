"""Unit and integration QA for IHSS forms, field mappings, and application flow."""

import io

from pypdf import PdfReader

from app.applications import service as app_service
from app.applications.profile_facts import program_facts
from app.applications.questions import group_questions
from app.applications.state import ApplicationState
from app.cases.models import CareRecipient, Caregiver, CaseProfile, Household
from app.eligibility.facts import write_fact
from app.forms.discovery import discover_fields
from app.forms.filler import fill_pdf, resolve_fields
from app.forms.schema_store import load_schema

ALL_IHSS_FORMS = [
    "soc-295", "soc-873", "soc-426a", "soc-426", "soc-829",
    "soc-839", "soc-846", "soc-2298", "soc-821", "soc-825",
    "soc-321", "soc-838", "soc-2255", "soc-2256", "soc-2302",
]


def _ihss_profile() -> CaseProfile:
    p = CaseProfile(
        id="ihss-test",
        care_recipient=CareRecipient(
            name="Sam Recipient",
            first_name="Sam",
            last_name="Recipient",
            date_of_birth="1950-06-15",
            state="CA",
            street_address="1 Main St",
            city="Oakland",
            county="Alameda",
            zip_code="94601",
            phone="510-555-0101",
            email="sam@example.com",
            veteran=True,
        ),
        caregiver=Caregiver(
            name="Alex Caregiver",
            first_name="Alex",
            last_name="Caregiver",
            date_of_birth="1980-02-03",
            relationship="Parent",
            phone="510-555-0102",
            email="alex@example.com",
            street_address="2 Oak St",
            city="Oakland",
            state="CA",
            county="Alameda",
            zip_code="94601",
        ),
        household=Household(size=2),
    )
    write_fact(p, "care_recipient.state", "CA")
    write_fact(p, "care_recipient.care_needs", ["Bathing or showering"])
    write_fact(p, "care_recipient.current_benefits", ["SSI"])
    write_fact(p, "caregiver.relationship", "Parent")
    return p


def test_every_ihss_schema_covers_all_discovered_pdf_fields():
    for form_id in ALL_IHSS_FORMS:
        schema_fields = set((load_schema(form_id).get("fields") or {}).keys())
        discovered = {f.name for f in discover_fields(form_id)}
        assert schema_fields == discovered, f"{form_id} mismatch: {schema_fields ^ discovered}"


def test_soc295_autofills_contact_ssi_roster_and_skips_absent_household_slots():
    profile = _ihss_profile()
    profile.answers["household.members"] = [
        {"id": "r1", "kind": "recipient", "name": "", "date_of_birth": "", "relationship": "Self"},
        {"id": "c1", "kind": "caregiver", "name": "", "date_of_birth": "", "relationship": "Child"},
    ]

    result = resolve_fields("soc-295", profile)
    resolved = result["resolved"]
    assert resolved["SOC 295 11"] == "510-555-0101"
    assert resolved["SOC 295 12"] == "sam@example.com"
    assert resolved["SOC 295 13"] == "06/15/1950"
    assert resolved["SOC 295 39"] == "/Yes"
    assert "SOC 295 40" not in resolved
    assert resolved["SOC 295 1043"] == "2 Oak St, Oakland, CA 94601"

    askable = {q["field"] for q in result["needs_user_input"]}
    assert "SOC 295 50" not in askable  # no spouse in household.members
    assert "SOC 295 57" not in askable  # no other household members
    assert "SOC 295 39" not in askable and "SOC 295 40" not in askable

    questions, _ = group_questions("soc-295", profile, askable)
    comm = next(q for q in questions if q.group_id == "communication_accommodations")
    assert comm.ask_when == "vision_status.recipient_blind == 'Yes'"


def test_soc295_marks_ssi_no_when_known_without_ssi_and_fills_roster_relationship():
    profile = _ihss_profile()
    write_fact(profile, "care_recipient.current_benefits", [])
    profile.answers["household.members"] = [
        {"id": "r1", "kind": "recipient", "name": "", "date_of_birth": "", "relationship": "Self"},
        {"id": "m1", "kind": "other", "name": "Pat Child", "date_of_birth": "1995-04-05", "relationship": "Sibling"},
    ]

    resolved = resolve_fields("soc-295", profile)["resolved"]
    assert "SOC 295 39" not in resolved
    assert resolved["SOC 295 40"] == "/Yes"
    assert resolved["SOC 295 55"] == "/Yes"  # Sibling -> Other Relative
    assert resolved["SOC 295 57"] == "Pat Child"
    assert resolved["SOC 295 58"] == "04/05/1995"


def test_soc426a_autofills_city_state_zip_and_other_relationship():
    profile = _ihss_profile()
    profile.caregiver.relationship = "Sibling"
    resolved = resolve_fields("soc-426a", profile)["resolved"]
    assert resolved["pg1-5"] == "Oakland, CA 94601"
    assert resolved["Pg1_16"] == "/Yes"
    assert resolved["pg1-11"] == "Sibling"


def test_soc873_autofills_recipient_and_skips_clinician_and_county_fields():
    profile = _ihss_profile()
    result = resolve_fields("soc-873", profile)
    resolved = result["resolved"]
    assert resolved["SOC 873  1"] == "Sam Recipient"
    assert resolved["SOC 873  2"] == "06/15/1950"
    assert resolved["SOC 873  3"] == "1 Main St, Oakland, CA 94601"
    assert resolved["SOC 873  4"] == "Alameda"
    assert resolved["SOC 873  9"] == "Sam Recipient"
    assert resolved["SOC 873  17"] == "Sam Recipient"

    askable = {q["field"] for q in result["needs_user_input"]}
    questions, covered = group_questions("soc-873", profile, askable)
    assert [q.field_id for q in questions] == ["ihss_case_number.ihss_case_number"]
    assert "SOC 873  6" in covered  # county worker skipped
    assert "soc 873 19" in covered  # clinician section skipped


def test_ihss_application_flow_uses_form_plan_merges_questions_and_stitches_pdfs(monkeypatch):
    profile = _ihss_profile()
    profile.answers["recipient.phone"] = "510-555-0101"
    profile.answers["recipient.email"] = "sam@example.com"
    stored: dict[tuple[str, str], ApplicationState] = {}

    monkeypatch.setattr(app_service, "get_app_state", lambda cid, prog: stored.get((cid, prog)))
    monkeypatch.setattr(app_service, "save_app_state", lambda st: stored.__setitem__((st.case_id, st.program), st))

    started = app_service.start_application("case-1", "IHSS", profile)
    assert started["form_ids"] == ["soc-295", "soc-873", "soc-426a"]
    qids = [q["field_id"] for q in started["questions"]]
    assert len(qids) == len(set(qids)), "questions must be deduplicated across SOC-295, SOC-873, SOC-426A"
    assert "recipient.phone" in program_facts(started["form_ids"], profile)
    assert "recipient.email" in program_facts(started["form_ids"], profile)
    assert started["profile_answers"]["recipient.phone"] == "510-555-0101"

    pdf_bytes = app_service.submit_answers(
        "case-1",
        "IHSS",
        {"ihss_case_number.ihss_case_number": "IHSS-999"},
        profile,
    )
    assert pdf_bytes.startswith(b"%PDF")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    # SOC-295 (8 pages) + SOC-873 (2 pages) + SOC-426A (3 pages) = 13 pages
    assert len(reader.pages) == 13
    # Every IHSS form fills individually too.
    for fid in ALL_IHSS_FORMS:
        assert fill_pdf(fid, profile).startswith(b"%PDF")
