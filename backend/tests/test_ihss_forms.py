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

    questions, covered = group_questions("soc-295", profile, askable)
    assert {"SOC 295 3", "SOC 295 4"} <= covered
    assert all(q.group_id != "application_details" for q in questions)
    ssn = next(q for q in questions if q.group_id == "recipient_social_security_number")
    assert ssn.text == ssn.group_prompt == "Full 9-digit Social Security number"
    assert not ssn.why_this_matters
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


def test_document_name_mismatch_checks_recipient_and_caregiver(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace
    import app.applications.documents as app_docs
    from app.intake.documents.upload import Upload

    profile = CaseProfile(
        id="case-name-check",
        care_recipient=CareRecipient(first_name="Maya", last_name="Poghosyan", name="Maya Poghosyan"),
        caregiver=Caregiver(first_name="Armen", last_name="Poghosyan", name="Armen Poghosyan"),
    )

    assert app_docs.check_document_name_mismatch(["MAYA POGHOSYAN"], {}, profile) is None
    assert app_docs.check_document_name_mismatch(["Poghosyan, Maya"], {}, profile) is None
    assert app_docs.check_document_name_mismatch(["Maya S. Poghosyan"], {}, profile) is None
    assert app_docs.check_document_name_mismatch(["Armen Poghosyan"], {}, profile) is None
    assert app_docs.check_document_name_mismatch([], {}, profile) is None
    assert app_docs.check_document_name_mismatch(["John Doe"], {}, CaseProfile(id="blank")) is None

    mismatch = app_docs.check_document_name_mismatch(["Maria Elena Garcia"], {}, profile)
    assert mismatch is not None
    assert mismatch.document_names == ["Maria Elena Garcia"]
    assert mismatch.recipient_name == "Maya Poghosyan"
    assert mismatch.caregiver_name == "Armen Poghosyan"
    assert "Maria Elena Garcia" in mismatch.message

    answer_mismatch = app_docs.check_document_name_mismatch(
        [],
        {"recipient.first_name": "Maria", "recipient.last_name": "Garcia"},
        profile,
    )
    assert answer_mismatch is not None
    assert answer_mismatch.document_names == ["Maria Garcia"]

    schema = app_docs.RawReading.model_json_schema()
    assert set(schema["required"]) == {
        "values",
        "document_names",
        "detected_document_type",
        "matches_expected_document",
    }

    monkeypatch.setattr(app_docs, "get_settings", lambda: SimpleNamespace(
        document_openai_endpoint="https://example.invalid",
        document_openai_deployment="doc-model",
    ))
    monkeypatch.setattr(app_docs, "open_client", lambda *args, **kwargs: None)
    monkeypatch.setattr(app_docs, "structured_completion", lambda *args, **kwargs: app_docs.RawReading(
        values=[],
        document_names=["Maria Elena Garcia"],
        detected_document_type="California identification card",
        matches_expected_document=True,
    ))
    monkeypatch.setattr(app_docs, "private_transport_logs", nullcontext)

    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), "CALIFORNIA IDENTIFICATION CARD Full Legal Name: Maria Elena Garcia DOB 05/14/1948")
    pdf_bytes = doc.tobytes()
    doc.close()

    result = app_docs.read_application_document(Upload.parse(pdf_bytes), [], profile)
    assert result.name_mismatch is not None
    assert result.name_mismatch.document_names == ["Maria Elena Garcia"]


def test_azure_document_intelligence_card_validation(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace
    import app.applications.document_intelligence as di
    import app.applications.documents as app_docs
    from app.core.config import Settings
    from app.intake.documents.upload import Upload
    import pymupdf
    import pytest

    assert Settings(document_intelligence_endpoint="https://ilera-docintel-01a341d5.cognitiveservices.azure.com").document_intelligence_endpoint
    with pytest.raises(ValueError):
        Settings(document_intelligence_endpoint="https://evil.example.com")

    assert di.expected_card_type("Photo ID") == "photo_id"
    assert di.expected_card_type("photo_id") == "photo_id"
    assert di.expected_card_type("Social Security card") == "social_security_card"
    assert di.expected_card_type("social_security_card") == "social_security_card"
    assert di.expected_card_type("Social Security benefit letter") is None
    assert di.expected_card_type("Medi-Cal card (Benefits Identification Card)") == "health_insurance_card"
    assert di.expected_card_type("medi_cal_card") == "health_insurance_card"
    assert di.expected_card_type("Recipient Medi\u2011Cal ID or award letter") == "health_insurance_card"
    assert di.expected_card_type("Proof of address") == "proof_of_address"
    assert di.expected_card_type("IHSS Health Care Certification (form SOC 873)") is None

    valid_dl = di._evaluate_result("photo_id", {
        "analyzeResult": {
            "documents": [{
                "docType": "idDocument.driverLicense",
                "confidence": 0.96,
                "fields": {
                    "FirstName": {"valueString": "MAYA"},
                    "LastName": {"valueString": "POGHOSYAN"},
                    "DateOfExpiration": {"valueDate": "2031-02-27"},
                },
            }],
        },
    })
    assert valid_dl.validation.valid_card is True
    assert valid_dl.validation.expired is False
    assert valid_dl.extracted_names == ["MAYA POGHOSYAN"]

    expired_dl = di._evaluate_result("photo_id", {
        "analyzeResult": {
            "documents": [{
                "docType": "idDocument.driverLicense",
                "confidence": 0.92,
                "fields": {
                    "FirstName": {"valueString": "MAYA"},
                    "LastName": {"valueString": "POGHOSYAN"},
                    "DateOfExpiration": {"valueDate": "2020-01-01"},
                },
            }],
        },
    })
    assert expired_dl.validation.valid_card is True
    assert expired_dl.validation.expired is True
    assert "expired" in expired_dl.validation.message.lower()

    not_a_card = di._evaluate_result("photo_id", {"analyzeResult": {"documents": []}})
    assert not_a_card.validation.valid_card is False

    wrong_card = di._evaluate_result("social_security_card", {
        "analyzeResult": {
            "documents": [{"docType": "idDocument.driverLicense", "confidence": 0.95, "fields": {}}],
        },
    })
    assert wrong_card.validation.valid_card is False

    valid_medi_cal = di._evaluate_result("health_insurance_card", {
        "analyzeResult": {
            "documents": [{
                "docType": "healthInsuranceCard.us",
                "confidence": 0.89,
                "fields": {
                    "Insurer": {"valueString": "MEDI-CAL"},
                    "Member": {"valueObject": {"Name": {"valueString": "Maria Elena Garcia"}}},
                },
            }],
        },
    })
    assert valid_medi_cal.validation.valid_card is True
    assert valid_medi_cal.extracted_names == ["Maria Elena Garcia"]

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), "MEDI-CAL BENEFITS IDENTIFICATION CARD Member: Maria Elena Garcia")
    pdf_bytes = doc.tobytes()
    doc.close()
    upload = Upload.parse(pdf_bytes)

    monkeypatch.setattr(di, "get_settings", lambda: SimpleNamespace(document_intelligence_endpoint="https://ilera-docintel-01a341d5.cognitiveservices.azure.com"))
    monkeypatch.setattr(di, "_analyze_with_azure", lambda endpoint, model_id, up: {
        "analyzeResult": {
            "documents": [{
                "docType": "healthInsuranceCard.us",
                "confidence": 0.91,
                "fields": {"Member": {"valueObject": {"Name": {"valueString": "Maria Elena Garcia"}}}},
            }],
        },
    })
    monkeypatch.setattr(app_docs, "get_settings", lambda: SimpleNamespace(
        document_openai_endpoint="https://example.invalid",
        document_openai_deployment="doc-model",
    ))
    monkeypatch.setattr(app_docs, "open_client", lambda *args, **kwargs: None)
    monkeypatch.setattr(app_docs, "structured_completion", lambda *args, **kwargs: app_docs.RawReading(
        values=[],
        document_names=[],
        detected_document_type="Medi-Cal Benefits Identification Card",
        matches_expected_document=True,
    ))
    monkeypatch.setattr(app_docs, "private_transport_logs", nullcontext)

    profile = CaseProfile(id="case-di", care_recipient=CareRecipient(first_name="Maya", last_name="Poghosyan", name="Maya Poghosyan"))
    result = app_docs.read_application_document(upload, [], profile, document_item="Medi-Cal card (Benefits Identification Card)")
    assert result.card_validation is not None
    assert result.card_validation.valid_card is True
    assert result.name_mismatch is not None
    assert result.name_mismatch.document_names == ["Maria Elena Garcia"]

    # Wrong document uploaded for "Recipient Medi‑Cal ID or award letter" (with non-breaking hyphen) flags clearly
    monkeypatch.setattr(di, "_analyze_with_azure", lambda endpoint, model_id, up: {"analyzeResult": {"documents": []}})
    monkeypatch.setattr(app_docs, "structured_completion", lambda *args, **kwargs: app_docs.RawReading(
        values=[],
        document_names=[],
        detected_document_type="Utility bill",
        matches_expected_document=False,
    ))
    wrong_doc_res = app_docs.read_application_document(
        upload, [], profile, document_item="Recipient Medi\u2011Cal ID or award letter"
    )
    assert wrong_doc_res.card_validation is not None
    assert wrong_doc_res.card_validation.valid_card is False

    # Semantic mismatch also catches totally unrelated uploads on non-card items (like SOC 873)
    unrelated_res = app_docs.read_application_document(
        upload, [], profile, document_item="Signed SOC 873 Health Care Certification"
    )
    assert unrelated_res.card_validation is not None
    assert unrelated_res.card_validation.valid_card is False
    assert "Utility bill" in unrelated_res.card_validation.message

    # Legitimate award letter for compound item "Recipient Medi‑Cal ID or award letter" is not falsely flagged
    monkeypatch.setattr(app_docs, "structured_completion", lambda *args, **kwargs: app_docs.RawReading(
        values=[],
        document_names=[],
        detected_document_type="Medi-Cal approval award letter",
        matches_expected_document=True,
    ))
    letter_res = app_docs.read_application_document(
        upload, [], profile, document_item="Recipient Medi\u2011Cal ID or award letter"
    )
    assert letter_res.card_validation is None

    # Fail-open behavior if Azure endpoint fails transiently.
    monkeypatch.setattr(di, "_analyze_with_azure", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("boom")))
    assert di.validate_card_upload(upload, "Photo ID") is None


def test_role_aware_photo_id_name_mismatch():
    import app.applications.document_intelligence as di
    import app.applications.documents as app_docs
    from app.cases.models import CareRecipient, Caregiver, CaseProfile

    assert di.expected_card_type("Care Recipient Photo ID") == "photo_id"
    assert di.expected_card_type("Caregiver Photo ID") == "photo_id"
    assert di.expected_card_type("recipient_photo_id") == "photo_id"
    assert di.expected_card_type("caregiver_photo_id") == "photo_id"

    profile = CaseProfile(
        id="case-roles",
        care_recipient=CareRecipient(first_name="Maya", last_name="Poghosyan", name="Maya Poghosyan"),
        caregiver=Caregiver(first_name="Armen", last_name="Poghosyan", name="Armen Poghosyan"),
    )

    assert app_docs.check_document_name_mismatch(["Maya Poghosyan"], {}, profile, "Care Recipient Photo ID") is None
    assert app_docs.check_document_name_mismatch(["Armen Poghosyan"], {}, profile, "Caregiver Photo ID") is None

    wrong_recipient = app_docs.check_document_name_mismatch(["Armen Poghosyan"], {}, profile, "Care Recipient Photo ID")
    assert wrong_recipient is not None
    assert "care recipient (Maya Poghosyan)" in wrong_recipient.message

    wrong_caregiver = app_docs.check_document_name_mismatch(["Maya Poghosyan"], {}, profile, "Caregiver Photo ID")
    assert wrong_caregiver is not None
    assert "caregiver (Armen Poghosyan)" in wrong_caregiver.message


def test_normalize_required_documents_splits_photo_ids():
    from app.applications.routes import _normalize_required_documents

    assert _normalize_required_documents(
        ["Photo ID", "Medi-Cal card (Benefits Identification Card)"], "IHSS", False
    ) == ["Care Recipient Photo ID", "Caregiver Photo ID", "Medi-Cal card (Benefits Identification Card)"]

    assert _normalize_required_documents(
        ["Caregiver and recipient driver's license or state ID"], "Medi-Cal", True
    ) == ["Care Recipient Photo ID", "Caregiver Photo ID"]

    assert _normalize_required_documents(["Photo ID"], "IHSS Provider", True) == ["Caregiver Photo ID"]
    assert _normalize_required_documents(["Photo ID"], "Medi-Cal", False) == ["Care Recipient Photo ID"]


def test_recipient_citizenship_status_from_profile():
    from app.applications.routes import _recipient_citizenship_status
    from app.cases.models import CareRecipient, CaseProfile

    citizen = CaseProfile(id="c1", care_recipient=CareRecipient(us_citizen=True))
    assert _recipient_citizenship_status(citizen) == "U.S. citizen"

    lpr = CaseProfile(
        id="c2",
        care_recipient=CareRecipient(us_citizen=False),
        answers={"recipient.citizenship_residency": "Lawful permanent resident"},
    )
    assert _recipient_citizenship_status(lpr) == "Lawful permanent resident"

    detail = CaseProfile(
        id="c3",
        care_recipient=CareRecipient(us_citizen=False),
        answers={
            "recipient.citizenship_residency": "Another immigration status",
            "recipient.immigration_status_detail": "Temporary Protected Status (TPS)",
        },
    )
    assert _recipient_citizenship_status(detail) == "Temporary Protected Status (TPS)"

    unsure = CaseProfile(
        id="c4",
        care_recipient=CareRecipient(us_citizen=False),
        answers={"recipient.citizenship_residency": "I'm not sure"},
    )
    assert _recipient_citizenship_status(unsure) is None

    from app.applications.routes import _recipient_name

    assert _recipient_name(CaseProfile(id="n1", care_recipient=CareRecipient(first_name="Liana", last_name="Kerobyan"))) == "Liana Kerobyan"
    assert _recipient_name(CaseProfile(id="n2", care_recipient=CareRecipient(name="Liana Kerobyan"))) == "Liana Kerobyan"
    assert _recipient_name(CaseProfile(id="n3")) is None


def test_start_and_submit_derive_known_intake_answers(monkeypatch):
    profile = _ihss_profile()
    profile.answers["caregiver.relationship"] = "Parent"
    profile.answers["recipient.program_statuses"] = {"IHSS": "Benefits stopped"}
    profile.answers["recipient.medicare_parts"] = ["Part A (hospital)"]
    profile.application_answers["applicant_ethnic_origin.ethnic_origin"] = "A. White"
    stored: dict[tuple[str, str], ApplicationState] = {}

    monkeypatch.setattr(app_service, "get_app_state", lambda cid, prog: stored.get((cid, prog)))
    monkeypatch.setattr(app_service, "save_app_state", lambda st: stored.__setitem__((st.case_id, st.program), st))

    started = app_service.start_application("case-derived", "IHSS", profile)
    assert started["profile_answers"]["recipient.first_name"] == "Sam"
    assert started["profile_answers"]["past_ihss.received_ihss_before"] == "Yes"
    assert started["profile_answers"]["applicant_ethnic_origin.ethnic_origin"] == "A. White"

    ihss_pdf = app_service.submit_answers("case-derived", "IHSS", {}, profile)
    assert PdfReader(io.BytesIO(ihss_pdf)).get_fields()["SOC 295 89"].get("/V") == "A. White"

    cfra = app_service.start_application("case-derived", "CFRA / FMLA", profile)
    assert cfra["profile_answers"]["patient_is_family_member.is_family_member"] == "Yes"

    medi_cal = app_service.start_application("case-derived", "Medi-Cal", profile)
    assert medi_cal["profile_answers"]["person_1_coverage.medicare_enrolled"] == "Yes"

    pdf_bytes = app_service.submit_answers("case-derived", "CFRA / FMLA", {}, profile)
    assert pdf_bytes.startswith(b"%PDF")


def test_program_question_pruning_and_intake_derivation(monkeypatch):
    profile = _ihss_profile()
    profile.care_recipient.age = 75
    profile.care_recipient.us_citizen = True
    profile.care_recipient.living_setting = "Own home"
    profile.care_recipient.current_benefits = []
    profile.household.size = 1
    profile.answers.update({
        "caregiver.relationship": "Sibling",
        "caregiver.sex": "Female",
        "recipient.sex": "Female",
        "recipient.preferred_language": "Armenian",
        "recipient.us_citizen": True,
        "recipient.marital_status": "Widowed",
        "recipient.living_setting": "Own home",
        "recipient.tax_filing_status": "No",
        "caregiver.claims_recipient": False,
        "recipient.claimed_as_dependent": "No",
        "recipient.condition_categories": ["Physical disability or mobility limitation"],
        "recipient.adl_needs": ["Bathing or showering"],
        "recipient.coverage_and_benefits": ["Medicare"],
        "recipient.medicare_parts": ["Part A (hospital)", "Part B (medical)"],
        "recipient.military_status": "None of these",
        "case.has_applied_or_received": "No",
    })
    stored: dict[tuple[str, str], ApplicationState] = {}
    monkeypatch.setattr(app_service, "get_app_state", lambda cid, prog: stored.get((cid, prog)))
    monkeypatch.setattr(app_service, "save_app_state", lambda st: stored.__setitem__((st.case_id, st.program), st))

    ihss = app_service.start_application("case-prune", "IHSS", profile)
    ihss_ids = {q["field_id"] for q in ihss["questions"]}
    assert ihss["profile_answers"]["past_ihss.received_ihss_before"] == "No"
    assert ihss["profile_answers"]["applicant_sex_and_gender.sex"] == "Female"
    assert ihss["profile_answers"]["provider_personal.gender"] == "Female"
    assert ihss["profile_answers"]["applicant_language_preferences.read_language"] == "14. Armenian"
    assert ihss["profile_answers"]["applicant_language_preferences.spoken_language"] == "14. Armenian"
    assert ihss["profile_answers"]["provider_relationship.relationship"] == "Other"
    assert ihss["profile_answers"]["provider_relationship_other.other_relationship"] == "Sibling"
    assert ihss["profile_answers"]["vision_status.recipient_blind"] == "No"
    assert "provider_personal_opt_in.wanted" in ihss_ids
    # Follow-ups ruled out by intake/resolved answers must not be sent at all.
    assert "ssi_ssp_living_arrangement.living_arrangement" not in ihss_ids
    assert "past_ihss_details.last_ihss_date_and_county" not in ihss_ids
    assert "spouse.spouse_name" not in ihss_ids
    assert "communication_accommodations.notices_of_action_accommodation" not in ihss_ids

    medical = app_service.start_application("case-prune", "Medi-Cal", profile)
    med_ids = {q["field_id"] for q in medical["questions"]}
    assert medical["profile_answers"]["person_1_citizenship.person_1_is_us_citizen"] == "Yes"
    assert medical["profile_answers"]["person_1_overview.person_1_gender"] == "Female"
    assert medical["profile_answers"]["person_1_details.writing_language"] == "Other"
    assert medical["profile_answers"]["person_1_details.writing_language_other"] == "Armenian"
    assert medical["profile_answers"]["person_1_details.speaking_language"] == "Other"
    assert medical["profile_answers"]["person_1_details.speaking_language_other"] == "Armenian"
    assert medical["profile_answers"]["person_1_overview.person_1_homeless"] == "No"
    assert medical["profile_answers"]["person_1_details.pregnant"] == "No"
    assert medical["profile_answers"]["person_1_health_coverage.person_1_disability"] == "Yes"
    assert medical["profile_answers"]["person_1_tax_info.plans_to_file"] == "No"
    assert medical["profile_answers"]["person_1_coverage.applying"] == "Yes"
    # Age-ineligible, citizen-ineligible, and non-filer follow-ups are pruned.
    assert "person_1_foster_care.person_1_foster_care_yes_no" not in med_ids
    assert "person_1_profile.ft_student" not in med_ids
    assert "person_1_citizenship_immigration.immigration_status" not in med_ids
    assert "person_1_coverage.qualifies_free_part_a" not in med_ids
    assert "primary_tax_filer_name.primary_first_name" not in med_ids
    assert "certified_status_opt_in.wanted" in med_ids





