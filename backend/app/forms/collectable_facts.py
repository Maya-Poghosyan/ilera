"""The facts intake collects once and shares across every program funnel.

Design contract (two layers, no overlap):
  - Intake asks a fact once; it is a SHARED fact, reused everywhere and never re-asked.
  - A program's application questions collect only what intake did not: the form-autofill
    fields, and any PROGRAM-SPECIFIC gate fact the plan declares a question for.

So a FormPlan gate fact must be one of exactly two things:
  1. an intake-shared fact (collected at intake, reused), or
  2. program-specific — and then the plan itself must carry the question to collect it,
     because intake questions are never re-asked.

`intake_shared_facts()` is the single definition of layer 1, derived from the intake
answer->profile projection (app.intake.mapping._BINDINGS), restricted to canonical facts.
Plan loading (app/forms/plan.py) enforces the contract against it.
"""

from __future__ import annotations

from functools import cache


@cache
def intake_shared_facts() -> frozenset[str]:
    """Facts intake collects and shares. Asked once at intake; never re-asked downstream."""
    from app.eligibility.facts import fact_registry
    from app.intake.mapping import _BINDINGS

    registry = set(fact_registry())
    return frozenset(path for path in _BINDINGS if path in registry)
