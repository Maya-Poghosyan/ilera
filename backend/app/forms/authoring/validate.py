"""Checks a form's field map against the PDF and the profile it draws on.

Every failure mode here is silent at runtime: `filler.resolve_fields` treats a bad
`profile_path` and an empty one identically (the field is reported `missing`, never
asked, and prints blank), and pypdf ignores a value written to a field name the PDF
doesn't have. This turns all of that into a list of strings.

Used in two places: inside the generator's retry loop, where the messages are fed back
to the model, and in `tests/test_form_maps.py` over the committed schemas.
"""

import re
from typing import Any

from app.forms.authoring.profile_paths import profile_paths, profile_values

# Boxes about somebody the profile does not describe, or that a person must sign
# themselves. Filling these from the profile puts a name on a legal document that
# nobody agreed to put there.
_NOT_OURS = re.compile(
    r"authorized representative|legal guardian|power of attorney|witness"
    r"|signature|\bsign(ed|ature)? (of|here|below)\b",
    re.I,
)


def validate_fields(
    fields: dict[str, Any],
    pdf_fields: list[dict],
    *,
    require_complete: bool = False,
) -> list[str]:
    """Problems with a `fields` map, phrased so a model or a human can act on them.

    `require_complete` also demands an entry for every fillable field in the PDF, which
    is what a freshly generated map should satisfy; hand-written maps are allowed to
    cover only part of a form.
    """
    allowed_paths = set(profile_paths())
    known_values = profile_values()
    by_name = {f["name"]: f for f in pdf_fields}
    problems: list[str] = []

    for name, spec in fields.items():
        if name not in by_name:
            problems.append(f'"{name}" is not a field in this PDF; it can never be filled')
            continue

        path = spec.get("profile_path")
        composite = spec.get("composite")
        has_auto_source = bool(path or spec.get("sealed_ssn") or spec.get("household_member") or composite)
        if path is not None and path not in allowed_paths:
            problems.append(
                f'"{name}": profile_path "{path}" is not a profile field intake fills, '
                "so it would print blank and never be asked"
            )
        if composite:
            for cpath in composite.get("paths") or []:
                if cpath not in allowed_paths:
                    problems.append(
                        f'"{name}": composite path "{cpath}" is not a profile field intake fills'
                    )
        if path is not None and _NOT_OURS.search(str(spec.get("label") or "")):
            problems.append(
                f'"{name}": "{spec.get("label")}" is about someone the applicant has '
                "to name, or a box they have to sign; it takes profile_path: null"
            )
        if not has_auto_source and not spec.get("needs_user_input"):
            problems.append(
                f'"{name}": has no profile_path, so it must set needs_user_input: true '
                "or it will print blank and never be asked"
            )

        options = by_name[name].get("options") or []
        value_map = spec.get("value_map") or {}
        if value_map and options:
            bad = [v for v in value_map.values() if v not in options]
            if bad:
                problems.append(
                    f'"{name}": value_map values {bad} are not export values of that '
                    f"field ({options})"
                )

        # Comparison is on the string form: `check_when` arrives as JSON true/false for
        # boolean paths, while the value sets are spelled out as text.
        expected = known_values.get(path or "")
        if expected:
            for key in ("check_when", "check_when_not"):
                val = spec.get(key)
                if val is not None:
                    items = val if isinstance(val, list) else [val]
                    bad_items = [item for item in items if str(item) not in expected]
                    if bad_items:
                        problems.append(
                            f'"{name}": {key} {bad_items!r} is never a value of {path}; '
                            f"it is one of {expected}"
                        )
            bad_keys = [k for k in value_map if str(k) not in expected]
            if bad_keys:
                problems.append(
                    f'"{name}": value_map keys {bad_keys} are never values of {path}; '
                    f"it is one of {expected}"
                )

    if require_complete:
        missing = [name for name in by_name if name not in fields]
        if missing:
            problems.append(f"no entry for: {missing}")

    return problems


def validate_groups(schema: dict[str, Any], *, require_all_askable: bool = True) -> list[str]:
    """Validate `groups` and `skip_fields` against `fields` in a committed schema."""
    from app.forms.groups import is_profile_path, load_groups, load_skips, parse_conditions

    fields = schema.get("fields") or {}
    groups = load_groups(schema)
    skips = load_skips(schema)
    if not groups and not skips:
        return []

    allowed_paths = set(profile_paths())
    answer_paths = {f"{g.id}.{i.key}" for g in groups for i in g.inputs} | {
        f"{g.id}_opt_in.wanted" for g in groups if g.opt_in
    }
    problems: list[str] = []
    claimed: dict[str, str] = {}

    for field_name in skips:
        if field_name not in fields:
            problems.append(f'skip_fields: "{field_name}" is not in fields')
        elif field_name in claimed:
            problems.append(f'"{field_name}" appears in skip_fields more than once')
        else:
            claimed[field_name] = "skip_fields"

    for group in groups:
        if group.applies_when:
            clauses = parse_conditions(group.applies_when)
            if clauses is None:
                problems.append(
                    f'group "{group.id}": unparseable applies_when {group.applies_when!r}'
                )
            else:
                for path, _, _ in clauses:
                    if is_profile_path(path):
                        if path not in allowed_paths:
                            problems.append(
                                f'group "{group.id}": applies_when uses unknown profile path {path!r}'
                            )
                    elif path not in answer_paths:
                        problems.append(
                            f'group "{group.id}": applies_when uses unknown question path {path!r}'
                        )
        for inp in group.inputs:
            if inp.ask_when:
                clauses = parse_conditions(inp.ask_when)
                if clauses is None:
                    problems.append(
                        f'group "{group.id}.{inp.key}": unparseable ask_when {inp.ask_when!r}'
                    )
                else:
                    for path, _, _ in clauses:
                        if not is_profile_path(path) and path not in answer_paths:
                            problems.append(
                                f'group "{group.id}.{inp.key}": ask_when uses unknown question path {path!r}'
                            )
            for target in dict.fromkeys(inp.target_fields()):
                if target not in fields:
                    problems.append(
                        f'group "{group.id}.{inp.key}": "{target}" is not in fields'
                    )
                elif target in claimed:
                    problems.append(
                        f'"{target}" is claimed by both {claimed[target]} and {group.id}.{inp.key}'
                    )
                else:
                    claimed[target] = f"{group.id}.{inp.key}"

    if require_all_askable:
        askable = {
            name for name, spec in fields.items()
            if isinstance(spec, dict) and not spec.get("profile_path") and not spec.get("composite")
        }
        unaccounted = sorted(askable - set(claimed))
        if unaccounted:
            problems.append(f"unaccounted askable fields (neither grouped nor skipped): {unaccounted}")

    return problems
