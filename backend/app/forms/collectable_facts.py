"""The facts the intake + application funnel can populate on a CaseProfile.

A FormPlan gate may only read a fact the funnel actually collects; otherwise the plan
could demand a conditional form the user is never given a way to trigger. This module is
the single definition of "collectable", and plan loading validates every gate against it
(app/forms/plan.py), so the invariant — by the end of intake + document gathering +
program questions, every gate fact is knowable — is enforced at load time, not by hand.

Sources, all canonical `profile_path` facts in the eligibility fact registry:
  - intake answers projected by app.intake.mapping (_BINDINGS), and
  - the application personal-details step (app.applications.profile_facts.FACTS),
    which writes the same facts through the intake projection.
"""

from __future__ import annotations

from functools import cache


@cache
def collectable_facts() -> frozenset[str]:
    from app.applications.profile_facts import FACTS, _facts_for_path  # noqa: F401
    from app.eligibility.facts import fact_registry
    from app.intake.mapping import _BINDINGS

    registry = set(fact_registry())
    facts: set[str] = {path for path in _BINDINGS if path in registry}

    # The application step edits the personal-detail facts in FACTS, keyed as intake answer
    # ids (recipient.* / caregiver.*). Canonicalize them to profile paths and keep the ones
    # the registry recognises, so editing them in the application also counts as collection.
    for answer_id in FACTS:
        subject, _, name = answer_id.partition(".")
        root = {"recipient": "care_recipient", "caregiver": "caregiver"}.get(subject)
        if root is None:
            continue
        name = name.replace("address.", "")
        if name in ("street", "city", "state", "zip"):
            name = {"street": "street_address", "zip": "zip_code"}.get(name, name)
        path = f"{root}.{name}"
        if path in registry:
            facts.add(path)

    return frozenset(facts)
