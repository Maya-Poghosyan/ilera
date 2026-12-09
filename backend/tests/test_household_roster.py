"""Household members carry id/name/date_of_birth, and SOC-295 autofills the roster."""

from app.cases.models import CaseProfile
from app.forms.filler import resolve_fields
from app.intake.household import valid_members


def _member(**kw):
    base = dict(name="", date_of_birth="", tax_link="Neither", income_other="", income_varies="No")
    return {**base, **kw}


def _valid_set():
    return [
        _member(id="r1", kind="recipient", relationship="Self", age=70, lives_with_recipient=True,
                employment_status="Retired", gross_monthly_income=1000,
                income_sources=["Social Security retirement or survivor benefits"]),
        _member(id="c1", kind="caregiver", relationship="Child", age=40, lives_with_recipient=True,
                employment_status="Employed full time", gross_monthly_income=5000, income_sources=["Wages"]),
        _member(id="o1", name="Jane Doe", date_of_birth="1990-05-02", kind="other", relationship="Child",
                age=35, lives_with_recipient=True, employment_status="Employed full time",
                gross_monthly_income=4000, income_sources=["Wages"]),
    ]


_ANSWERS = {"recipient.marital_status": "No", "caregiver.relationship": "Child"}


def test_members_with_id_name_dob_validate():
    assert valid_members(_valid_set(), _ANSWERS)


def test_member_missing_id_or_bad_date_is_invalid():
    members = _valid_set()
    bad_date = [dict(members[0]), dict(members[1]), {**members[2], "date_of_birth": "not-a-date"}]
    assert not valid_members(bad_date, _ANSWERS)
    no_id = [dict(members[0]), dict(members[1]), {k: v for k, v in members[2].items() if k != "id"}]
    assert not valid_members(no_id, _ANSWERS)


def test_soc295_roster_fills_member_name_and_dob():
    profile = CaseProfile(id="t")
    profile.answers["household.members"] = _valid_set()
    resolved = resolve_fields("soc-295", profile)["resolved"]
    # The one non-recipient, non-spouse member is roster member 1.
    assert resolved.get("SOC 295 57") == "Jane Doe"
    assert resolved.get("SOC 295 58") == "05/02/1990"
    # No second roster member, so member-2 fields are not filled.
    assert "SOC 295 64" not in resolved
