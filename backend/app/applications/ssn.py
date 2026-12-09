"""Seal SSNs supplied at form-fill time, the same way intake does.

A deferred SSN is collected later as an application answer whose key is a PDF field id
mapped to `sealed_ssn: <subject>` in the form schema. Those answers must be sealed into
the profile's encrypted `sealed_ssns` and removed from the application answers, so a
deferred SSN never persists as plaintext in application_states or application_answers —
matching the intake seal (app/intake/ssn.py).
"""

from __future__ import annotations

from functools import cache
from typing import Any

from app.intake.ssn import normalize_ssn


@cache
def _sealed_ssn_fields() -> dict[str, str]:
    """PDF field id -> subject, for every form field mapped to a sealed SSN."""
    from app.forms.schema_store import all_schemas

    out: dict[str, str] = {}
    for schema in all_schemas():
        for field_id, spec in (schema.get("fields") or {}).items():
            subject = spec.get("sealed_ssn")
            if subject:
                out[field_id] = subject
    return out


def seal_application_ssns(answers: dict[str, Any], sealed_out: dict[str, str]) -> dict[str, Any]:
    """Encrypt any sealed-SSN form answers into `sealed_out` (subject -> envelope) and return
    the answers with those keys removed.

    Key Vault I/O happens here, before any DB transaction. A blank or malformed SSN is dropped
    without sealing, never stored as plaintext.
    """
    from app.core.field_crypto import encrypt_field

    sealed_fields = _sealed_ssn_fields()
    if not any(k in sealed_fields for k in answers):
        return answers
    cleaned = dict(answers)
    for field_id, subject in sealed_fields.items():
        if field_id not in cleaned:
            continue
        raw = cleaned.pop(field_id)  # remove plaintext regardless of validity
        value = normalize_ssn(raw) if isinstance(raw, str) else None
        if value is not None:
            sealed_out[subject] = encrypt_field(value)
    return cleaned
