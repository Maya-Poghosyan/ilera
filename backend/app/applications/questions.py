"""Turn a program's form fields into the fewest questions, and answers back into PDF values.

Fields that ask for the same fact across forms become one question; each answer is then
written to every box it fills."""

import re
from typing import Any, Optional

from app.applications.state import AppQuestion
from app.cases.models import CaseProfile
from app.forms.groups import (
    GroupInput,
    applies,
    is_profile_path,
    load_groups,
    load_skips,
    parse_conditions,
    pdf_values,
)
from app.forms.schema_store import load_schema


def _clean_label(text: str) -> str:
    """Trim a form label/tooltip down to a readable question prompt."""
    text = " ".join((text or "").split())
    # Drop a leading "Section 1 – ..." style prefix, keeping the field's own label.
    for sep in (". ", " - ", " \u2013 "):
        if sep in text and text.lower().startswith("section"):
            text = text.split(sep, 1)[1]
            break
    # The frontend marks optional fields and select controls itself.
    text = re.sub(r"\s*[—–-]\s*optional\s*\)$", ")", text, flags=re.I)
    text = re.sub(r"\s*\(\s*optional\s*\)\s*$", "", text, flags=re.I)
    text = re.sub(r"\s*\(\s*(?:select|choose|check)(?:\s+only)?\s+one\s*\)\s*$", "", text, flags=re.I)
    return text.strip()


def build_question(
    field_name: str, label: str, spec_type: str, form_id: str, info
) -> AppQuestion:
    """Compose a single AppQuestion, enriched with the real PDF field type/options."""
    if info is not None:
        qtype = info.intake_type
        options = list(info.options)
    else:
        qtype = _SPEC_TYPE_TO_INTAKE.get(spec_type, "short_text")
        options = []
    return AppQuestion(
        field_id=field_name,
        text=_clean_label(label) or field_name,
        type=qtype,
        required=True,
        options=options,
        form_id=form_id,
        fields=[field_name],
        option_values={o: o for o in options},
    )


_SPEC_TYPE_TO_INTAKE = {
    "text": "short_text",
    "checkbox": "boolean",
    "radio": "single_select",
    "choice": "single_select",
    "date": "short_text",
}


def group_questions(
    form_id: str, profile: CaseProfile, askable: set[str]
) -> tuple[list[AppQuestion], set[str]]:
    """Questions from a form's committed groups, and the fields they account for.

    A group that can't apply to this profile — a second household member's details for a
    one-person household — is dropped whole, so none of its boxes are ever mentioned.
    Fields the group pass marked office-use are accounted for without being asked.
    """
    schema = load_schema(form_id)
    covered: set[str] = set(load_skips(schema))
    questions: list[AppQuestion] = []

    for group in load_groups(schema):
        targets = {f for f in group.target_fields() if f in askable}
        if not targets:
            continue
        covered |= targets
        # Some person blocks use their one schema condition for a follow-up.
        # The household limit still applies, including to the relationship grid.
        size = profile.household.size
        age = profile.care_recipient.age
        person = re.match(r"person_(\d+)_", group.id) if form_id == "ccfrm604" else None
        if person and size is not None and int(person[1]) > size:
            continue
        if form_id == "ccfrm604" and group.id == "person_1_foster_care" and age is not None and not (18 <= age <= 26):
            continue
        if form_id == "soc-295" and group.id == "spouse":
            if profile.answers.get("recipient.marital_status") in {"No", "Widowed", "Separated or divorced"}:
                continue
        if not applies(group, profile):
            continue
        clauses = parse_conditions(group.applies_when or "")
        ask_when = (
            group.applies_when
            if clauses and not all(is_profile_path(c[0]) for c in clauses)
            else ""
        )
        # An input whose every box the profile already fills is not a question.
        asking = [i for i in group.inputs if set(i.target_fields()) & askable]
        if form_id == "ccfrm604" and group.id == "household_relationships" and size is not None:
            asking = [i for i in asking if all(int(n) <= size for n in re.findall(r"person_(\d+)", i.key))]
        if form_id == "ccfrm604" and group.id == "person_1_profile" and age is not None and not (18 <= age <= 20):
            asking = [i for i in asking if i.key != "ft_student"]
        if not asking:
            continue
        if group.opt_in:
            # A section that is the applicant's choice — naming a representative,
            # picking a dental plan — costs one yes/no unless they want it.
            opt_in_id = f"{group.id}_opt_in"
            has_intro = bool(group.opt_in_title or group.opt_in_link)
            questions.append(
                AppQuestion(
                    field_id=f"{opt_in_id}.wanted",
                    text=group.opt_in,
                    type="single_select",
                    options=["Yes", "No"],
                    why_this_matters=group.opt_in_help,
                    helper_link=dict(group.opt_in_link) if group.opt_in_link else None,
                    standalone=has_intro,
                    form_id=form_id,
                    group_id=opt_in_id,
                    group_prompt=group.opt_in_title,
                    input="wanted",
                    ask_when=ask_when,
                )
            )
            ask_when = f'{opt_in_id}.wanted == "Yes"'
        for inp in asking:
            questions.append(
                AppQuestion(
                    field_id=f"{group.id}.{inp.key}",
                    text=_clean_label(inp.label),
                    type=inp.type,
                    required=inp.required,
                    options=list(inp.options),
                    why_this_matters=inp.help or group.help,
                    form_id=form_id,
                    fields=list(inp.fields),
                    option_values=dict(inp.option_values),
                    option_fields={k: list(v) for k, v in inp.option_fields.items()},
                    group_id=group.id,
                    group_prompt=group.prompt,
                    input=inp.key,
                    ask_when=inp.ask_when or ask_when,
                )
            )
    return questions, covered


def _clause_applies(
    parent: str,
    op: str,
    expected: Any,
    questions: dict[str, AppQuestion],
    answers: dict[str, Any],
    seen: set[str],
    *,
    fallback_if_unknown: bool,
) -> bool:
    if parent in seen:
        return False
    value = answers.get(parent)
    if value in (None, "", []):
        return fallback_if_unknown if parent not in questions else False
    values = value if isinstance(value, list) else [value]
    matches = str(expected).casefold() in {str(v).casefold() for v in values}
    if matches != (op == "=="):
        return False
    if parent not in questions:
        return True
    return _answer_applies_seen(questions[parent], questions, answers, seen | {parent})


def _answer_applies_seen(
    question: AppQuestion,
    questions: dict[str, AppQuestion],
    answers: dict[str, Any],
    seen: set[str],
) -> bool:
    if not question.ask_when:
        return True
    clauses = parse_conditions(question.ask_when)
    if not clauses:
        return True
    any_known = any(parent in questions or parent in answers for parent, _, _ in clauses)
    if not any_known:
        return True
    return any(
        _clause_applies(parent, op, expected, questions, answers, seen, fallback_if_unknown=len(clauses) == 1)
        for parent, op, expected in clauses
    )


def answer_applies(question: AppQuestion, questions: dict[str, AppQuestion], answers: dict[str, Any]) -> bool:
    """A saved follow-up must still have an active chain of parent answers at PDF fill time."""
    return _answer_applies_seen(question, questions, answers, set())


def _has_editable_ancestor(
    question: AppQuestion,
    questions: dict[str, AppQuestion],
    editable_ids: set[str],
    seen: set[str] | None = None,
) -> bool:
    if not question.ask_when:
        return False
    clauses = parse_conditions(question.ask_when)
    if not clauses:
        return False
    visited = seen or set()
    for parent, _, _ in clauses:
        if parent in visited:
            continue
        if parent in editable_ids:
            return True
        if parent in questions and _has_editable_ancestor(questions[parent], questions, editable_ids, visited | {parent}):
            return True
    return False


def is_ruled_out(
    question: AppQuestion,
    questions: dict[str, AppQuestion],
    known_answers: dict[str, Any],
    editable_ids: set[str],
    dropped_ids: set[str] | None = None,
) -> bool:
    """Whether a follow-up's condition is already definitively falsified by non-editable known answers."""
    if not question.ask_when:
        return False
    clauses = parse_conditions(question.ask_when)
    if not clauses:
        return False
    # If any ancestor in the condition chain will be answered on screen, it is not ruled out yet.
    if _has_editable_ancestor(question, questions, editable_ids):
        return False
    dropped = dropped_ids or set()
    # If every clause parent was already pruned out (e.g. a grandchild of a ruled-out section), prune this too.
    if all(parent in dropped for parent, _, _ in clauses):
        return True
    # Every clause parent is either prefilled/derived or absent from this form.
    any_settled = any(parent in known_answers for parent, _, _ in clauses)
    if not any_settled:
        return False
    return not answer_applies(question, questions, known_answers)


def merge_question(existing: AppQuestion, addition: AppQuestion) -> None:
    """Fold a second form's copy of the same question into the one already asked."""
    existing.fields = list(dict.fromkeys([*existing.fields, *addition.fields]))
    for label, names in addition.option_fields.items():
        merged = [*existing.option_fields.get(label, []), *names]
        existing.option_fields[label] = list(dict.fromkeys(merged))
    existing.option_values.update(addition.option_values)
    for label in addition.options:
        if label not in existing.options:
            existing.options.append(label)
    if existing.form_id != addition.form_id:
        existing.form_id = ""  # it now fills more than one form


_RECORD = re.compile(
    r"(person|household\s*member|member|insurance|income|dependent|child|employer|"
    r"applicant|parent|spouse)\s*#?\s*(\d+)|(primary\s+contact)",
    re.I,
)


_NOISE = re.compile(
    r"\([^)]*\)|(?:person|household\s*member|member|insurance|income|dependent|child|"
    r"employer|applicant|parent|spouse)\s*#?\s*\d+|primary\s+contact|"
    r"\b(this|that|their|they|the)\b",
    re.I,
)


_GROUP_SUFFIX = re.compile(r"_(opt_in|profile|details|contact|info)$")


def _record_key(text: str) -> Optional[str]:
    """A `<noun>:<number>` scope from a record marker in `text`, or None.

    "Primary contact" collapses onto person 1 so a form's prose name for the applicant
    and its numbered table row are the same record.
    """
    marker = _RECORD.search(text)
    if not marker:
        return None
    if marker.group(3):  # "primary contact"
        return "person:1"
    noun = marker.group(1).lower().replace(" ", "")
    return f"{noun}:{marker.group(2) or '1'}"


def _scope(question: AppQuestion) -> str:
    """Which record a question is about — the person/policy/source it belongs to.

    Both a group id (`household_member_2`, `insurance_1`, `person_3_profile`) and a
    record marker in the text ("Household member 2", "Other insurance #1") name a
    record, and they must resolve to the *same* key so a loose reprint of a boxed field
    folds into the group that owns it. So both are reduced to `<noun>:<number>`. A
    named block with no numbered record (an address, a representative) is scoped by its
    group id, minus role suffixes so a section and its opt-in agree. A question with
    neither is scoped to the primary record ("").
    """
    if question.group_id:
        keyed = _record_key(question.group_id.replace("_", " "))
        if keyed:
            return keyed
        base = question.group_id
        while True:
            stripped = _GROUP_SUFFIX.sub("", base)
            if stripped == base:
                break
            base = stripped
        return f"g:{base}"
    return _record_key(f"{question.group_prompt} {question.text}") or ""


def _fact(question: AppQuestion) -> tuple[str, str]:
    """What a question asks, and which record it asks it about.

    A form names the same person two ways — "Person 1" in its table, "the Primary
    Contact" in its opening — and labels the same box "Middle name" in one place and
    "Person 1 (Primary Contact) middle name" in another: same record, same fact. But
    "Household member 1" and "Household member 2" are different records, so their
    identically-worded boxes are different facts and must not be merged.
    """
    scope = _scope(question)
    asked = _NOISE.sub(" ", question.text)
    return scope, "".join(c for c in asked.lower() if c.isalnum())


def same_fact(
    question: AppQuestion, asked: list[AppQuestion]
) -> Optional[AppQuestion]:
    """The question already on screen that this one repeats, if there is one."""
    fact = _fact(question)
    if not fact[1]:
        return None
    for other in asked:
        if other.type == question.type and _fact(other) == fact:
            return other
    return None


def to_pdf_value(question: AppQuestion, raw: Any) -> Optional[str]:
    """Translate a user's answer into the concrete AcroForm value pypdf expects."""
    if raw is None or raw == "" or raw == []:
        return None
    if question.type == "boolean":
        truthy = raw is True or str(raw).strip().lower() in ("true", "yes", "1")
        return "/Yes" if truthy else "/Off"
    if question.type in ("single_select", "multi_select"):
        if isinstance(raw, list):
            return ", ".join(question.option_values.get(str(v), str(v)) for v in raw)
        return question.option_values.get(str(raw), str(raw))
    return str(raw)


def grouped_values(question: AppQuestion, raw: Any) -> dict[str, str]:
    """Where a grouped answer lands, using the split declared when the group was drafted."""
    return pdf_values(
        GroupInput(
            key=question.input or question.field_id,
            label=question.text,
            type=question.type,
            fields=question.fields,
            options=question.options,
            option_fields=question.option_fields,
            option_values=question.option_values,
        ),
        raw,
    )
