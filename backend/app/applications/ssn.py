"""Seal SSNs supplied at form-fill time, the same way intake does.

A deferred SSN is collected later as an application answer whose key is a PDF field id
mapped to `sealed_ssn` in the form schema. Those answers must be sealed into the profile's
encrypted `sealed_ssns` and removed from the application answers, so a deferred SSN never
persists as plaintext in application_states or application_answers — matching the intake
seal (app/intake/ssn.py).

A `sealed_ssn` spec is either a plain subject string ("recipient") or a household-member
reference {"who":"member","index":N}; the member reference resolves against the profile's
roster to a "household:<member id>" subject, so a member's SSN is keyed by its stable id.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from app.cases.models import CaseProfile
from app.intake.ssn import normalize_ssn


@cache
def _sealed_ssn_specs() -> dict[str, Any]:
    """PDF field id -> its sealed_ssn spec (subject string or member reference dict)."""
    from app.forms.schema_store import all_schemas

    out: dict[str, Any] = {}
    for schema in all_schemas():
        for field_id, spec in (schema.get("fields") or {}).items():
            sealed = spec.get("sealed_ssn")
            if sealed:
                out[field_id] = sealed
    return out


@cache
def _grouped_ssn_fields() -> dict[str, tuple[list[str], Any]]:
    """Grouped question field_id (`<group.id>.<input.key>`) -> (pdf_field_ids, sealed_ssn spec)."""
    from app.forms.schema_store import all_schemas

    specs = _sealed_ssn_specs()
    out: dict[str, tuple[list[str], Any]] = {}
    for schema in all_schemas():
        for group in schema.get("groups") or []:
            gid = group.get("id")
            if not gid:
                continue
            for inp in group.get("inputs") or []:
                key = inp.get("key")
                fields = [f for f in (inp.get("fields") or []) if f in specs]
                if key and fields:
                    qid = f"{gid}.{key}"
                    existing_fields, _ = out.get(qid, ([], None))
                    merged = list(dict.fromkeys([*existing_fields, *fields]))
                    out[qid] = (merged, specs[fields[0]])
    return out


def sealed_ssn_subjects_for(form_ids: list[str], profile: CaseProfile) -> dict[str, str]:
    """Freeze each sealed-SSN field's subject against the current roster: field id -> subject.

    Captured when the form is rendered so a later roster reorder cannot reattach a member's
    SSN to a different member. Only fields whose subject resolves now are included.
    """
    from app.forms.filler import _sealed_subject
    from app.forms.schema_store import load_schema

    out: dict[str, str] = {}
    specs = _sealed_ssn_specs()
    for form_id in form_ids:
        for field_id in (load_schema(form_id).get("fields") or {}):
            if field_id in specs:
                subject = _sealed_subject(profile, specs[field_id])
                if subject:
                    out[field_id] = subject
    return out


def seal_application_ssns(
    answers: dict[str, Any], sealed_out: dict[str, str], profile: CaseProfile,
    *, bound_subjects: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Encrypt any sealed-SSN form answers into `sealed_out` (subject -> envelope) and return
    the answers with those keys removed.

    Accepts both raw PDF field keys (e.g. "SOC 295 6") and grouped question keys
    (e.g. "recipient_social_security_number.ssn", "household_member_1.ssn").
    A plain string subject ("recipient", "caregiver") resolves directly. A member/spouse
    reference uses the subject frozen in `bound_subjects` at form render; without a frozen
    binding it is dropped unsealed rather than resolved live, so a roster reorder can never
    seal to the wrong member. Key Vault I/O happens here, before any DB transaction.
    """
    from app.core.field_crypto import encrypt_field
    _ = profile

    specs = _sealed_ssn_specs()
    grouped = _grouped_ssn_fields()
    bound = bound_subjects or {}
    if not any(k in specs or k in grouped for k in answers):
        return answers
    cleaned = dict(answers)
    for answer_key in list(cleaned):
        if answer_key in specs:
            pdf_fields, spec = [answer_key], specs[answer_key]
        elif answer_key in grouped:
            pdf_fields, spec = grouped[answer_key]
        else:
            continue
        raw = cleaned.pop(answer_key)  # remove plaintext regardless of validity
        value = normalize_ssn(raw) if isinstance(raw, str) else None
        if isinstance(spec, str):
            subject = spec
        else:
            subject = next((bound[f] for f in pdf_fields if f in bound), None)
        if value is not None and subject:
            sealed_out[subject] = encrypt_field(value)
    return cleaned
