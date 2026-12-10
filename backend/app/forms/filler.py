"""Form filling engine.

Loads field-map schemas from data/form_schemas/<form_id>.json, resolves values from a
CaseProfile, and writes them into the fillable PDF templates under data/forms/ (shipped in
the image; the single source for discovery, filling and authoring) using pypdf.
"""

from __future__ import annotations

import io
import os
from typing import Any

from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, NameObject

from app.cases.models import CaseProfile
from app.forms.schema_store import all_schemas, load_schema
from app.forms.store import get_form_bytes

FORMS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "forms")


def _roster_members(profile: CaseProfile) -> list[dict]:
    """Household members for a form roster: everyone except the recipient (the applicant),
    their spouse, and the caregiver, who all get their own dedicated form fields. Order is
    the stored order, stable across fills."""
    members = profile.answers.get("household.members")
    if not isinstance(members, list):
        return []
    return [m for m in members if isinstance(m, dict) and m.get("kind") == "other"]


def _sealed_subject(profile: CaseProfile, spec: Any) -> str | None:
    """The sealed_ssns key for a sealed_ssn spec: a plain subject string ("recipient"), or
    {"who":"member","index":N} / {"who":"spouse"} resolved to "household:<that member's id>"."""
    if isinstance(spec, str):
        return spec
    if isinstance(spec, dict):
        members = profile.answers.get("household.members")
        members = members if isinstance(members, list) else []
        if spec.get("who") == "spouse":
            spouse = next((m for m in members if isinstance(m, dict) and m.get("kind") == "spouse"), None)
            mid = spouse.get("id") if isinstance(spouse, dict) else None
            return f"household:{mid}" if mid else None
        if spec.get("who") == "member":
            roster = _roster_members(profile)
            idx = spec.get("index", 1) - 1
            if 0 <= idx < len(roster):
                mid = roster[idx].get("id")
                return f"household:{mid}" if mid else None
    return None


def _household_slot_exists(profile: CaseProfile, spec: Any) -> bool:
    """Whether a spouse or Nth other-member slot exists when household.members was reported."""
    members = profile.answers.get("household.members")
    if not isinstance(members, list) or not members:
        return True  # household roster wasn't collected; fall back to asking
    if isinstance(spec, dict):
        if spec.get("who") == "spouse":
            return any(isinstance(m, dict) and m.get("kind") == "spouse" for m in members)
        if spec.get("who") == "member":
            idx = spec.get("index", 1) - 1
            return 0 <= idx < len(_roster_members(profile))
    return True


def _household_value(profile: CaseProfile, spec: dict) -> Any:
    """Resolve a household_member spec: {"who": "spouse"|"member", "index": N, "attr": "name"|"date_of_birth"|"relationship"}."""
    who = spec.get("who")
    members = profile.answers.get("household.members")
    members = members if isinstance(members, list) else []
    if who == "spouse":
        member = next((m for m in members if isinstance(m, dict) and m.get("kind") == "spouse"), None)
    else:
        roster = _roster_members(profile)
        idx = spec.get("index", 1) - 1
        member = roster[idx] if 0 <= idx < len(roster) else None
    value = member.get(spec.get("attr")) if isinstance(member, dict) else None
    return value or None


def _dig(obj: Any, path: str) -> Any:
    cur: Any = obj
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            cur = getattr(cur, part, None)
        if cur is None:
            return None
    return cur


def _matches_check(value: Any, check_when: Any) -> bool:
    """Whether a profile or household value satisfies a checkbox check_when / check_when_not condition."""
    targets = check_when if isinstance(check_when, list) else [check_when]
    if isinstance(value, list):
        return any(target in value for target in targets)
    for target in targets:
        if isinstance(value, bool) or isinstance(target, bool):
            if str(value).lower() == str(target).lower():
                return True
        elif value == target or str(value) == str(target):
            return True
    return False


def _format_composite(profile: CaseProfile, composite: dict) -> str | None:
    """Build a single string (e.g. City, State ZIP or full address) from multiple profile paths."""
    paths = composite.get("paths") or []
    values: dict[str, str] = {}
    for path in paths:
        raw = _dig(profile, path)
        values[path.rsplit(".", 1)[-1]] = str(raw).strip() if raw not in (None, "", []) else ""
    if not any(values.values()):
        return None
    fmt = composite.get("format")
    if fmt == "city_state_zip":
        tail = " ".join(p for p in (values.get("state", ""), values.get("zip_code", "")) if p)
        return ", ".join(p for p in (values.get("city", ""), tail) if p) or None
    if fmt == "full_address":
        tail = " ".join(p for p in (values.get("state", ""), values.get("zip_code", "")) if p)
        return ", ".join(p for p in (values.get("street_address", ""), values.get("city", ""), tail) if p) or None
    template = composite.get("template", "")
    if not template:
        return ", ".join(v for v in values.values() if v) or None
    return " ".join(template.format(**values).split()).strip(" ,") or None


def _date_part(value: Any, part: str) -> Any:
    from datetime import date
    if not isinstance(value, str) or not value:
        return value
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return value
    return {"month": parsed.strftime("%m"), "day": parsed.strftime("%d"), "year": parsed.strftime("%Y")}.get(part, value)


def _transform(value: Any, transform: str) -> Any:
    if transform == "join_list" and isinstance(value, list):
        return ", ".join(str(v) for v in value)
    if transform == "hours_weekly_to_monthly" and isinstance(value, (int, float)):
        return str(round(value * 4.33))
    return value


def list_schemas() -> list[dict]:
    """Return metadata for all available form schemas."""
    schemas: list[dict] = []
    for data in all_schemas():
        meta = data.get("_meta", {})
        fields = data.get("fields", {})
        mapped_count = sum(
            1 for f in fields.values()
            if f.get("profile_path") or f.get("sealed_ssn") or f.get("household_member") or f.get("composite")
        )
        total_in_map = len(fields)
        schemas.append({
            "form_id": meta.get("form_id", ""),
            "title": meta.get("title", ""),
            "program": meta.get("program", ""),
            "agency": meta.get("agency", ""),
            "source_url": meta.get("source_url", ""),
            "pdf_path": meta.get("pdf_path", ""),
            "total_pdf_fields": meta.get("total_fields", 0),
            "mapped_fields": mapped_count,
            "total_schema_fields": total_in_map,
        })
    return sorted(schemas, key=lambda s: s["form_id"])


def resolve_fields(form_id: str, profile: CaseProfile) -> dict[str, Any]:
    """Return resolved field values and lists of missing/needs_user_input fields."""
    schema = load_schema(form_id)
    fields_map = schema.get("fields", {})

    resolved: dict[str, Any] = {}
    missing: list[str] = []
    needs_user_input: list[dict] = []

    for pdf_field, spec in fields_map.items():
        profile_path = spec.get("profile_path")
        label = spec.get("label", pdf_field)
        field_type = spec.get("type", "text")

        # A sealed SSN: decrypt only here, at fill time. Absent/undecryptable -> user supplies it.
        sealed_subject = spec.get("sealed_ssn")
        if sealed_subject:
            if not _household_slot_exists(profile, sealed_subject):
                missing.append(pdf_field)
                continue
            subject = _sealed_subject(profile, sealed_subject)
            envelope = profile.sealed_ssns.get(subject) if subject else None
            if envelope:
                from app.core.field_crypto import FieldCryptoError, decrypt_field
                try:
                    resolved[pdf_field] = decrypt_field(envelope)
                except FieldCryptoError:
                    needs_user_input.append({"field": pdf_field, "label": label, "type": field_type})
            else:
                needs_user_input.append({"field": pdf_field, "label": label, "type": field_type})
            continue

        # A household roster field (member/spouse name, date of birth, or relationship).
        household = spec.get("household_member")
        if household:
            if not _household_slot_exists(profile, household):
                missing.append(pdf_field)
                continue
            value = _household_value(profile, household)
            if value:
                if field_type == "checkbox" and "check_when" in spec:
                    if _matches_check(value, spec["check_when"]):
                        resolved[pdf_field] = "/Yes"
                    continue
                if household.get("attr") == "date_of_birth":
                    from datetime import date
                    try:
                        value = date.fromisoformat(str(value)).strftime("%m/%d/%Y")
                    except ValueError:
                        pass
                resolved[pdf_field] = str(value)
            else:
                needs_user_input.append({"field": pdf_field, "label": label, "type": field_type})
            continue

        # A composite field built from multiple profile paths (e.g. City, State ZIP).
        composite = spec.get("composite")
        if composite:
            value = _format_composite(profile, composite)
            if value:
                resolved[pdf_field] = value
            elif spec.get("needs_user_input"):
                needs_user_input.append({"field": pdf_field, "label": label, "type": field_type})
            else:
                missing.append(pdf_field)
            continue

        if spec.get("needs_user_input") and not profile_path:
            needs_user_input.append({"field": pdf_field, "label": label, "type": field_type})
            continue

        if not profile_path:
            needs_user_input.append({"field": pdf_field, "label": label, "type": field_type})
            continue

        value = _dig(profile, profile_path)
        fact_meta = profile.fact_metadata.get(profile_path)
        known_empty_list = value == [] and fact_meta is not None and fact_meta.availability == "known"

        if value in (None, "") or (value == [] and not (known_empty_list and field_type == "checkbox" and ("check_when" in spec or "check_when_not" in spec))):
            if spec.get("needs_user_input"):
                needs_user_input.append({"field": pdf_field, "label": label, "type": field_type})
            else:
                missing.append(pdf_field)
            continue

        transform = spec.get("transform")
        if transform:
            value = _transform(value, transform)

        if spec.get("date_part"):
            value = _date_part(value, spec["date_part"])
        elif spec.get("format") == "date" and isinstance(value, str) and value:
            from datetime import date
            try:
                value = date.fromisoformat(value).strftime("%m/%d/%Y")
            except ValueError:
                pass

        # Handle checkbox fields with check_when / check_when_not
        if field_type == "checkbox" and "check_when" in spec:
            if _matches_check(value, spec["check_when"]):
                resolved[pdf_field] = "/Yes"
            continue
        if field_type == "checkbox" and "check_when_not" in spec:
            if not _matches_check(value, spec["check_when_not"]):
                resolved[pdf_field] = "/Yes"
            continue

        # Handle radio/checkbox/text with value_map
        value_map = spec.get("value_map")
        if value_map and isinstance(value_map, dict):
            mapped = value_map.get(str(value))
            if mapped is not None:
                resolved[pdf_field] = mapped
            elif spec.get("needs_user_input"):
                needs_user_input.append({"field": pdf_field, "label": label, "type": field_type})
            else:
                missing.append(pdf_field)
            continue

        if isinstance(value, bool):
            resolved[pdf_field] = "/Yes" if value else "/Off"
        elif isinstance(value, list):
            resolved[pdf_field] = ", ".join(str(v) for v in value)
        else:
            resolved[pdf_field] = str(value)

    return {
        "resolved": resolved,
        "missing": missing,
        "needs_user_input": needs_user_input,
    }


def _pdf_rel(form_id: str) -> str:
    return load_schema(form_id).get("_meta", {}).get("pdf_path", "")


def pdf_path(form_id: str) -> str | None:
    """The form template's local path when it exists on disk, for authoring/extraction.

    Filling reads bytes via `form_bytes` (blob-backed); use this only for local tooling.
    """
    pdf_rel = _pdf_rel(form_id)
    full = os.path.join(FORMS_DIR, pdf_rel) if pdf_rel else ""
    return full if full and os.path.exists(full) else None


def form_bytes(form_id: str) -> bytes | None:
    """The form template's PDF bytes from blob (local fallback), or None when missing."""
    return get_form_bytes(_pdf_rel(form_id))


def form_exists(form_id: str) -> bool:
    """Whether the form's template can be fetched. Used to validate plans and discovery."""
    return form_bytes(form_id) is not None


def write_values(form_id: str, values: dict[str, Any]) -> bytes:
    """The form's PDF with `values` written into its AcroForm fields."""
    data = form_bytes(form_id)
    if data is None:
        raise FileNotFoundError(f"No PDF template found for form {form_id}")
    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(data)))  # append preserves the AcroForm structure
    acroform_ref = writer._root_object.get(NameObject("/AcroForm"))
    if acroform_ref is not None:
        acroform = acroform_ref.get_object() if hasattr(acroform_ref, "get_object") else acroform_ref
        # Viewers render the filled values instead of stale appearance streams.
        acroform[NameObject("/NeedAppearances")] = BooleanObject(True)
    for page in writer.pages:
        writer.update_page_form_field_values(page, values)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def fill_pdf(form_id: str, profile: CaseProfile) -> bytes:
    """The form filled from a CaseProfile."""
    return write_values(form_id, resolve_fields(form_id, profile)["resolved"])
