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

    A plain string subject ("recipient") resolves directly. A member/spouse reference uses the
    subject frozen in `bound_subjects` at form render; without a frozen binding it is dropped
    unsealed rather than resolved live, so a roster reorder can never seal to the wrong member.
    Key Vault I/O happens here, before any DB transaction. A blank/malformed SSN, or a field
    whose subject cannot be resolved, is dropped without sealing, never stored as plaintext.
    """
    from app.core.field_crypto import encrypt_field
    # `profile` is kept for signature stability; member/spouse subjects now come only from the
    # frozen bindings, never from a live positional lookup.
    _ = profile

    specs = _sealed_ssn_specs()
    bound = bound_subjects or {}
    if not any(k in specs for k in answers):
        return answers
    cleaned = dict(answers)
    for field_id, spec in specs.items():
        if field_id not in cleaned:
            continue
        raw = cleaned.pop(field_id)  # remove plaintext regardless of validity
        value = normalize_ssn(raw) if isinstance(raw, str) else None
        # A plain string subject ("recipient") has no positional ambiguity, so live resolution is
        # safe. A member/spouse reference must use the subject frozen at render; falling back to
        # live positional resolution here could seal to the wrong member after a reorder, so an
        # unbound reference is dropped unsealed instead.
        if isinstance(spec, str):
            subject = spec
        else:
            subject = bound.get(field_id)
        if value is not None and subject:
            sealed_out[subject] = encrypt_field(value)
    return cleaned
