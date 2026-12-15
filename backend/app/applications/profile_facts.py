"""Personal details an application's forms read from the shared case profile.

- Each form field with a `profile_path` reads one of these facts at fill time
- Step 1 of an application shows every fact its forms use, prefilled from the profile and editable
- Saving a fact writes the intake answer it is projected from, so intake, eligibility and every
  other application see the same value
"""

from typing import Any

from app.applications.state import AppQuestion
from app.cases.models import CaseProfile
from app.forms.schema_store import load_schema
from app.intake.documents.fields import QUESTIONS
from app.intake.logic import answer_context
from app.intake.mapping import map_answers_to_profile

RECIPIENT_GROUP = "profile.recipient"
CAREGIVER_GROUP = "profile.caregiver"
GROUP_PROMPTS = {
    RECIPIENT_GROUP: "The person you care for",
    CAREGIVER_GROUP: "You, the caregiver",
}

# Fact id (the intake answer id, or a caregiver contact attribute) -> group and on-screen label.
FACTS: dict[str, tuple[str, str]] = {
    "recipient.first_name": (RECIPIENT_GROUP, "First name"),
    "recipient.last_name": (RECIPIENT_GROUP, "Last name"),
    "recipient.date_of_birth": (RECIPIENT_GROUP, "Date of birth"),
    "recipient.address.street": (RECIPIENT_GROUP, "Street address"),
    "recipient.address.city": (RECIPIENT_GROUP, "City"),
    "recipient.address.state": (RECIPIENT_GROUP, "State"),
    "recipient.address.zip": (RECIPIENT_GROUP, "ZIP code"),
    "recipient.phone": (RECIPIENT_GROUP, "Phone number"),
    "recipient.email": (RECIPIENT_GROUP, "Email address"),
    "caregiver.first_name": (CAREGIVER_GROUP, "First name"),
    "caregiver.last_name": (CAREGIVER_GROUP, "Last name"),
    "caregiver.date_of_birth": (CAREGIVER_GROUP, "Date of birth"),
    "caregiver.relationship": (CAREGIVER_GROUP, "The person you care for is your…"),
    "caregiver.phone": (CAREGIVER_GROUP, "Phone number"),
    "caregiver.email": (CAREGIVER_GROUP, "Email address"),
    "caregiver.address.street": (CAREGIVER_GROUP, "Street address"),
    "caregiver.address.city": (CAREGIVER_GROUP, "City"),
    "caregiver.address.state": (CAREGIVER_GROUP, "State"),
    "caregiver.address.zip": (CAREGIVER_GROUP, "ZIP code"),
}

# Contact details kept on the caregiver directly (from the account), not as intake answers,
# plus optional recipient contact fields.
CONTACT = {"caregiver.phone": "phone", "caregiver.email": "email"}
OPTIONAL = set(CONTACT) | {"recipient.phone", "recipient.email"}

_ADDRESS = {"street_address": "street", "city": "city", "state": "state", "zip_code": "zip"}
_NAME = ("first_name", "last_name")


def _facts_for_path(path: str) -> list[str]:
    """The facts a form's `profile_path` is built from; empty for ones edited elsewhere."""
    root, _, name = path.partition(".")
    subject = {"care_recipient": "recipient", "caregiver": "caregiver"}.get(root)
    if subject is None:
        return []
    if name == "name":
        return [f"{subject}.{part}" for part in _NAME]
    if name in _ADDRESS:
        return [f"{subject}.address.{_ADDRESS[name]}"]
    if subject == "caregiver" and name == "address":
        return [f"caregiver.address.{part}" for part in _ADDRESS.values()]
    fact = f"{subject}.{name}"
    return [fact] if fact in FACTS else []


def _facts_for_spec(spec: dict) -> list[str]:
    paths: list[str] = []
    if spec.get("profile_path"):
        paths.append(spec["profile_path"])
    composite = spec.get("composite")
    if isinstance(composite, dict):
        paths.extend(composite.get("paths") or [])
    return [fact for path in paths for fact in _facts_for_path(path)]


def program_facts(form_ids: list[str], profile: CaseProfile) -> list[str]:
    """Facts the program's forms use, in screen order.

    - A recipient who lives with the caregiver shares the caregiver's address, so it is asked once
    - Optional contact facts left blank during intake are not re-asked on every application
    """
    used = {fact for form_id in form_ids
            for spec in (load_schema(form_id).get("fields") or {}).values()
            if isinstance(spec, dict)
            for fact in _facts_for_spec(spec)}
    if profile.answers.get("caregiver.coresidence") == "Yes":
        used = {f.replace("recipient.address.", "caregiver.address.", 1) for f in used}
    return [
        fact for fact in FACTS
        if fact in used and (fact not in OPTIONAL or fact_value(profile, fact) is not None)
    ]


def _profile_attribute(profile: CaseProfile, fact: str) -> Any:
    """The typed profile value a fact is projected onto, e.g. caregiver.address.zip -> caregiver.zip_code."""
    subject, _, name = fact.partition(".")
    branch = profile.care_recipient if subject == "recipient" else profile.caregiver
    if name.startswith("address."):
        part = name.removeprefix("address.")
        name = next(attr for attr, p in _ADDRESS.items() if p == part)
    return getattr(branch, name, None)


def fact_value(profile: CaseProfile, fact: str) -> Any:
    """The fact's current value: the intake answer, else the typed profile value (e.g. from the account)."""
    if fact in CONTACT:
        return getattr(profile.caregiver, CONTACT[fact]) or None
    value = answer_context(profile.answers).get(fact)
    if value in ("", None):
        value = _profile_attribute(profile, fact)
    return None if value in ("", None) else value


def fact_questions(facts: list[str]) -> list[AppQuestion]:
    questions = []
    for fact in facts:
        group, label = FACTS[fact]
        intake = QUESTIONS.get(fact, {})
        questions.append(AppQuestion(
            field_id=fact,
            text=label,
            type=intake.get("type", "short_text"),
            required=fact not in OPTIONAL,
            options=[] if intake.get("type") == "state_dropdown" else list(intake.get("options") or []),
            group_id=group,
            group_prompt=GROUP_PROMPTS[group],
            input=fact,
        ))
    return questions


def is_fact(field_id: str) -> bool:
    return field_id in FACTS


_FAMILY_RELATIONSHIPS = {
    "Spouse or domestic partner",
    "Parent",
    "Parent-in-law",
    "Child",
    "Sibling",
    "Grandparent",
    "Grandchild",
    "Other relative",
}


_DISABILITY_CONDITIONS = {
    "Physical disability or mobility limitation",
    "Blindness or significant vision loss",
    "Intellectual or developmental disability",
    "Autism",
    "Memory loss, Alzheimer's disease, or another form of dementia",
    "Mental health condition",
}

_HOUSED_LIVING_SETTINGS = {
    "Own home",
    "Family member's home",
    "Assisted living or a licensed residential care setting",
    "Nursing home or skilled nursing facility",
    "Hospital",
    "Rehabilitation facility",
    "Group home",
}

_SOC295_LANGUAGES = {
    "English": "8. English",
    "Spanish": "2. Spanish - NOA will be issued in Spanish",
    "Mandarin": "11. Mandarin",
    "Cantonese": "3. Cantonese",
    "Tagalog": "6. Tagalog",
    "Vietnamese": "30. Vietnamese",
    "Korean": "5. Korean",
    "Armenian": "14. Armenian",
    "Farsi": "29. Farsi",
    "Russian": "23. Russian",
    "Arabic": "26. Arabic",
    "Japanese": "4. Japanese",
    "Cambodian": "13. Cambodian",
    "Hmong": "17. Hmong",
    "ASL": "1. American Sign Language (AMISLAN or ASL)",
    "Other": "7. Other non-English",
}


def intake_derived_answers(profile: CaseProfile) -> dict[str, Any]:
    """Form question answers unambiguously known from intake answers, keyed by question field_id."""
    ctx = answer_context(profile.answers)
    derived: dict[str, Any] = {}

    recipient_sex = ctx.get("recipient.sex") or profile.care_recipient.gender
    if recipient_sex in ("Female", "Male"):
        derived["applicant_sex_and_gender.sex"] = recipient_sex
        derived["person_1_overview.person_1_gender"] = recipient_sex

    caregiver_sex = ctx.get("caregiver.sex") or profile.caregiver.gender
    if caregiver_sex in ("Female", "Male"):
        derived["provider_personal.gender"] = caregiver_sex
        derived["provider_gender.gender"] = caregiver_sex

    lang = ctx.get("recipient.preferred_language")
    if lang:
        if lang in _SOC295_LANGUAGES:
            derived["applicant_language_preferences.read_language"] = _SOC295_LANGUAGES[lang]
            derived["applicant_language_preferences.spoken_language"] = _SOC295_LANGUAGES[lang]
        if lang in ("English", "Spanish"):
            derived["person_1_details.writing_language"] = lang
            derived["person_1_details.speaking_language"] = lang
        else:
            other_lang = (ctx.get("recipient.preferred_language_other") or "").strip() if lang == "Other" else lang
            derived["person_1_details.writing_language"] = "Other"
            derived["person_1_details.speaking_language"] = "Other"
            if other_lang:
                derived["person_1_details.writing_language_other"] = other_lang
                derived["person_1_details.speaking_language_other"] = other_lang

    rel = ctx.get("caregiver.relationship") or profile.caregiver.relationship
    # Intake names the recipient relative to the provider. SOC 426A asks the inverse.
    inverse = {"Parent": "Child", "Child": "Parent", "Spouse or domestic partner": "Spouse/Domestic Partner"}
    other_inverse = {
        "Parent-in-law": "Child-in-law",
        "Sibling": "Sibling",
        "Grandparent": "Grandchild",
        "Grandchild": "Grandparent",
        "Friend": "Friend",
        "Neighbor": "Neighbor",
    }
    if rel in inverse:
        derived["provider_relationship.relationship"] = inverse[rel]
    elif rel in {*other_inverse, "Other relative"}:
        derived["provider_relationship.relationship"] = "Other"
        if rel in other_inverse:
            derived["provider_relationship_other.other_relationship"] = other_inverse[rel]

    email = fact_value(profile, "recipient.email")
    if email:
        derived["primary_contact.email"] = email
        derived["applicant_contact.email"] = email

    recipient_phone = fact_value(profile, "recipient.phone")
    if recipient_phone:
        derived["ssn_and_phone.phone"] = recipient_phone
        derived["recipient_contact.telephone"] = recipient_phone
        derived["applicant_contact.telephone"] = recipient_phone
        derived["person_1_phones.person_1_primary_number"] = recipient_phone

    caregiver_name = (
        profile.caregiver.name
        or f"{profile.caregiver.first_name} {profile.caregiver.last_name}".strip()
    )
    if caregiver_name:
        derived["protective_supervision_coverage_providers.provider_1_name"] = caregiver_name
    caregiver_phone = fact_value(profile, "caregiver.phone")
    if caregiver_phone:
        derived["protective_supervision_coverage_providers.provider_1_phone"] = caregiver_phone

    for target, source in [
        ("ihss_provider_number.provider_number", "provider_identifiers.provider_number"),
        ("provider_personal.gender", "provider_gender.gender"),
        ("provider_gender.gender", "provider_personal.gender"),
        ("applicant_sex_and_gender.sex", "person_1_overview.person_1_gender"),
        ("person_1_overview.person_1_gender", "applicant_sex_and_gender.sex"),
        ("applicant_contact.email", "primary_contact.email"),
        ("primary_contact.email", "applicant_contact.email"),
        ("provider_personal.ssn", "provider_ssn.ssn"),
        ("provider_ssn.ssn", "provider_personal.ssn"),
        ("recipient_social_security_number.ssn", "person_1_coverage.ssn"),
        ("person_1_coverage.ssn", "recipient_social_security_number.ssn"),
    ]:
        if profile.application_answers.get(source):
            derived.setdefault(target, profile.application_answers[source])

    if rel in _FAMILY_RELATIONSHIPS:
        derived["patient_is_family_member.is_family_member"] = "Yes"
    elif rel in {"Friend", "Neighbor"}:
        derived["patient_is_family_member.is_family_member"] = "No"

    coverage = ctx.get("recipient.coverage_and_benefits")
    coverage_list = coverage if isinstance(coverage, list) else []
    coverage_known = bool(coverage_list) and "I'm not sure" not in coverage_list

    medicare_parts = ctx.get("recipient.medicare_parts")
    if isinstance(medicare_parts, list) and medicare_parts and "I'm not sure" not in medicare_parts:
        if "Neither" in medicare_parts:
            derived["medicare_part_a.has_part_a"] = "No"
            derived["medicare_part_b.has_part_b"] = "No"
            derived["medicare_part_d.has_part_d"] = "No"
            derived["person_1_coverage.medicare_enrolled"] = "No"
        else:
            has_a = "Part A (hospital)" in medicare_parts
            has_b = "Part B (medical)" in medicare_parts
            derived["medicare_part_a.has_part_a"] = "Yes" if has_a else "No"
            derived["medicare_part_b.has_part_b"] = "Yes" if has_b else "No"
            if has_a or has_b:
                derived["person_1_coverage.medicare_enrolled"] = "Yes"
    elif "Medicare" in coverage_list or profile.care_recipient.insurance == "medicare":
        derived["person_1_coverage.medicare_enrolled"] = "Yes"
    elif coverage_known:
        derived["person_1_coverage.medicare_enrolled"] = "No"

    if "Employer or private insurance" in coverage_list or "VA health care" in coverage_list:
        derived["person_1_profile.other_health_insurance"] = "Yes"
    elif "No health coverage" in coverage_list:
        derived["person_1_profile.other_health_insurance"] = "No"

    if "SSI" in coverage_list or "SSI" in profile.care_recipient.current_benefits:
        derived["receives_ssi_ssp.receives_ssi_ssp"] = "Yes"
    elif coverage_known:
        derived["receives_ssi_ssp.receives_ssi_ssp"] = "No"

    statuses = ctx.get("recipient.program_statuses")
    touched = ctx.get("recipient.programs_touched")
    has_applied = ctx.get("case.has_applied_or_received")
    if isinstance(statuses, dict) and statuses.get("IHSS") in {"Currently receiving benefits", "Benefits stopped", "Renewal due"}:
        derived["past_ihss.received_ihss_before"] = "Yes"
    elif has_applied == "No" or (has_applied == "Yes" and isinstance(touched, list) and touched and "IHSS" not in touched):
        derived["past_ihss.received_ihss_before"] = "No"

    marital = ctx.get("recipient.marital_status")
    marital_map = {"Yes": "Married", "No": "Single", "Widowed": "Widowed"}
    if marital in marital_map:
        derived["person_1_details.marital_status"] = marital_map[marital]

    living_setting = ctx.get("recipient.living_setting") or profile.care_recipient.living_setting
    if living_setting in _HOUSED_LIVING_SETTINGS:
        derived["person_1_overview.person_1_homeless"] = "No"

    if ctx.get("recipient.pregnancy_postpartum") == "No" or (
        profile.care_recipient.age is not None and not (10 <= profile.care_recipient.age <= 55)
    ):
        derived["person_1_details.pregnant"] = "No"

    military = ctx.get("recipient.military_status")
    if military in {"Surviving spouse of a veteran", "Dependent of a veteran"}:
        derived["spouse_of_veteran.is_spouse_or_child_of_veteran"] = "Yes"
        derived["person_1_profile.related_to_service_member"] = "Yes"
        derived["person_1_citizenship_immigration.military_status"] = "Yes"
    elif military == "Current active-duty service member" or (
        military == "Veteran" and ctx.get("recipient.va_discharge_character") == "Honorable"
    ):
        derived["person_1_citizenship_immigration.military_status"] = "Yes"
    elif military == "None of these":
        derived["spouse_of_veteran.is_spouse_or_child_of_veteran"] = "No"
        derived["person_1_citizenship_immigration.military_status"] = "No"

    us_citizen = ctx.get("recipient.us_citizen")
    if us_citizen is None:
        us_citizen = profile.care_recipient.us_citizen
    citizenship = ctx.get("recipient.citizenship_residency")
    if us_citizen is True or citizenship == "U.S. national":
        derived["person_1_citizenship.person_1_is_us_citizen"] = "Yes"
    elif us_citizen is False or citizenship in {"Lawful permanent resident", "Another immigration status"}:
        derived["person_1_citizenship.person_1_is_us_citizen"] = "No"
        if citizenship == "Lawful permanent resident":
            derived["person_1_citizenship_immigration.immigration_status"] = "Lawful Permanent Resident"
        else:
            imm_detail = ctx.get("recipient.immigration_status_detail")
            if imm_detail and imm_detail not in {"Another status", "I'm not sure", "Prefer not to answer"}:
                derived["person_1_citizenship_immigration.immigration_status"] = imm_detail

    foster = ctx.get("recipient.foster_care_at_18")
    if foster in ("Yes", "No"):
        derived["person_1_foster_care.person_1_foster_care_yes_no"] = foster

    conditions = ctx.get("recipient.condition_categories")
    if isinstance(conditions, list) and conditions:
        if any(c in _DISABILITY_CONDITIONS for c in conditions):
            derived["person_1_health_coverage.person_1_disability"] = "Yes"
        if "Blindness or significant vision loss" not in conditions:
            derived["vision_status.recipient_blind"] = "No"
            derived["vision_status.recipient_visually_impaired"] = "No"

    adl_needs = ctx.get("recipient.adl_needs")
    if isinstance(adl_needs, list) and adl_needs:
        real_adls = [a for a in adl_needs if a not in {"None of these", "I'm not sure"}]
        if real_adls:
            derived["person_1_health_coverage.person_1_long_term_care"] = "Yes"
            derived["patient_requires_assistance.requires_assistance"] = "Yes"
        elif "None of these" in adl_needs:
            derived["person_1_health_coverage.person_1_long_term_care"] = "No"

    if profile.household.size == 1:
        derived["person_1_coverage.applying"] = "Yes"

    tax_status = ctx.get("recipient.tax_filing_status")
    if tax_status == "Yes, their own return":
        derived["person_1_tax_info.plans_to_file"] = "Yes"
    elif tax_status == "Yes, jointly with a spouse":
        derived["person_1_tax_info.plans_to_file"] = "Yes"
        derived["person_1_tax_info.filing_status"] = "Married filing jointly"
    elif tax_status == "No":
        derived["person_1_tax_info.plans_to_file"] = "No"

    cg_claims = ctx.get("caregiver.claims_recipient")
    other_claims = ctx.get("recipient.claimed_as_dependent")
    if cg_claims is True:
        derived["person_1_tax_info.claimed_as_dependent"] = "Yes"
        if profile.caregiver.first_name:
            derived["person_1_tax_info.taxpayer_first_name"] = profile.caregiver.first_name
        if profile.caregiver.last_name:
            derived["person_1_tax_info.taxpayer_last_name"] = profile.caregiver.last_name
    elif other_claims == "Yes":
        derived["person_1_tax_info.claimed_as_dependent"] = "Yes"
    elif cg_claims is False and other_claims == "No":
        derived["person_1_tax_info.claimed_as_dependent"] = "No"

    if (profile.care_recipient.gross_monthly_income or 0) > 0 or (profile.household.reported_income_monthly or 0) > 0:
        derived["anyone_on_application_has_income.has_income"] = "Yes"
    elif profile.household.size == 1 and profile.care_recipient.gross_monthly_income == 0:
        derived["anyone_on_application_has_income.has_income"] = "No"

    return derived


def apply_facts(profile: CaseProfile, values: dict[str, Any]) -> CaseProfile:
    """Write edited facts into the profile through the intake projection."""
    intake = {fact: value for fact, value in values.items() if fact not in CONTACT}
    if intake:
        map_answers_to_profile(intake, profile)
    for fact, attribute in CONTACT.items():
        if fact in values:
            setattr(profile.caregiver, attribute, str(values[fact] or "").strip())
    return profile
