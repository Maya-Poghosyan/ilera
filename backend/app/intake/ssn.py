"""Seal SSNs out of intake answers before anything is persisted.

An SSN enters as plaintext in an intake answer (over TLS). This moves it into the
profile's encrypted `sealed_ssns` and removes the plaintext from the answer dict, so the
stored answers — and every projection of them — never contain a raw SSN. Decryption
happens only at form-fill time.

Deferral ("I'll add this later") is simply the SSN question left blank: nothing to seal,
and the program-specific questions collect it later, where it is sealed the same way.
"""

from __future__ import annotations

import re
from typing import Any

from app.cases.models import CaseProfile

# Intake answer id -> subject key under profile.sealed_ssns.
SSN_ANSWERS = {"recipient.ssn": "recipient", "caregiver.ssn": "caregiver"}
_DIGITS = re.compile(r"\D")


def normalize_ssn(raw: str) -> str | None:
    """A 9-digit SSN with separators stripped, or None when it is not a valid SSN."""
    digits = _DIGITS.sub("", raw or "")
    return digits if len(digits) == 9 else None


def seal_answer_ssns(answers: dict[str, Any], profile: CaseProfile) -> dict[str, Any]:
    """Encrypt any SSN answers into profile.sealed_ssns and drop them from `answers`.

    Returns answers with the SSN keys removed. A blank or malformed SSN is dropped without
    sealing (treated as "not provided"), never stored as plaintext.
    """
    from app.core.field_crypto import encrypt_field

    cleaned = dict(answers)
    for answer_id, subject in SSN_ANSWERS.items():
        if answer_id not in cleaned:
            continue
        raw = cleaned.pop(answer_id)  # remove plaintext regardless of validity
        value = normalize_ssn(raw) if isinstance(raw, str) else None
        if value is not None:
            profile.sealed_ssns[subject] = encrypt_field(value)
    return cleaned
