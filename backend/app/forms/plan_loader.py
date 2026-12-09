"""Load FormPlan models from the authored JSON in data/form_plans/.

The committed files are the single source of truth; they ship in the image, exactly like
the eligibility program_policies.
"""

from __future__ import annotations

import json
import os
from functools import cache

from app.forms.plan import FormPlan

_SEED_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "form_plans")


@cache
def _plans() -> dict[str, FormPlan]:
    out: dict[str, FormPlan] = {}
    if not os.path.isdir(_SEED_DIR):
        return out
    for fname in sorted(os.listdir(_SEED_DIR)):
        if fname.endswith(".json"):
            with open(os.path.join(_SEED_DIR, fname), encoding="utf-8") as fh:
                plan = FormPlan.model_validate(json.load(fh))
            out[plan.program_id] = plan
    return out


def get_form_plan(program_id: str) -> FormPlan | None:
    plan = _plans().get(program_id)
    return plan.model_copy(deep=True) if plan else None


def list_form_plans() -> list[FormPlan]:
    return [p.model_copy(deep=True) for p in _plans().values()]
