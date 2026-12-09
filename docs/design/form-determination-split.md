# Splitting eligibility evaluation from form-need determination

## The problem

Two different questions are tangled together today:

1. **Eligibility** — "Does this person qualify for the program?"
2. **Form need** — "Given this person, which forms, documents and next steps make up the packet they print and bring to an office?"

They are answered by different machinery, neither of which is a clean, gated, auditable
determination:

- **Eligibility verdict** is already modelled well: `ProgramPolicy` (`policy.py`) → authored
  JSON under `data/program_policies/` → `engine.py` interprets pathways/criteria →
  `ProgramEvaluation`. No forms leak into it. Keep this as-is.
- **Form need** is produced two incompatible ways at once:
  - The eligibility *specialist LLM* emits free-text `required_documents` / `next_steps` /
    `missing_info` on `EligibilityResult` (`cases/models.py`). These are a byproduct of the
    eligibility pass, not a determination.
  - Which actual PDF **forms** to stitch comes from a static dict `PROGRAM_FORMS` in
    `applications/service.py` — flat, per-program, with **no conditions**. Every IHSS
    applicant gets the same two forms regardless of their situation.
  - Whether a *program* applies comes from `program_is_active()` — hand-written Python
    conditionals over the profile, a third place gates live.

So "what forms you need" is spread across an LLM side-effect, a static dict, and imperative
Python, and none of it expresses the per-condition logic gates the flow actually requires
(e.g. IHSS needs SOC 873 only when the recipient needs ADL help).

## The split

Two independent evaluators over the same `CaseProfile` facts, sharing only the fact
registry (`facts.py`) and the rule evaluator (`rules.py`):

```
                 CaseProfile (facts, addressed by profile_path)
                    |                              |
         ProgramPolicy                        FormPlan
         (authored, data)                     (authored, data)
                    |                              |
      engine.evaluate_program()        forms.determine_forms()
                    |                              |
         ProgramEvaluation                 FormPlanResult
      (qualify / not / pending)      (forms + documents + next_steps)
```

- **Eligibility evaluation** answers *qualification only*. Its result loses the forms-flow
  fields. Unchanged engine; trimmed output contract.
- **Form-need determination** is a new, parallel, pure function. No LLM at runtime. It reads
  an authored `FormPlan` spec and runs its gates with the existing `evaluate_rule`.

The two never call each other. The application flow may *show* eligibility alongside the
form plan, but neither computes the other.

## New: the `FormPlan` authored spec

One `FormPlan` per program, authored as JSON under `data/form_plans/<program_id>.json`,
loaded by a `@cache`d loader exactly like `program_policies`. Each form / document /
next-step carries an optional `when` gate in the **same rule language** criteria already use
(`rules.py`), referencing the same canonical `profile_path` facts.

```python
# app/forms/plan.py  (model)

class Gated(BaseModel):
    """A line item included only when its gate passes. No gate => always included."""
    when: Optional[str] = None          # rule over facts, validated by rules.validate_rule
    facts: list[str] = []               # profile_paths the gate references (declared, like Criterion)

class PlanForm(Gated):
    form_id: str                        # must resolve to a shipped PDF (forms.filler.pdf_path)

class PlanDocument(Gated):
    doc_id: str                         # a source-document key (ties to DOCUMENT_GUIDES)

class PlanStep(Gated):
    text: str                           # a concrete next action, incl. the office to visit

class FormPlan(BaseModel):
    program_id: str                     # matches ProgramPolicy.program_id / specialist doc_key
    program_name: str = ""
    plan_version: str                   # bump when authored plan changes (mirrors ruleset_version)
    applies_when: Optional[str] = None  # program-level gate; replaces program_is_active()
    applies_facts: list[str] = []
    forms: list[PlanForm] = []
    documents: list[PlanDocument] = []
    next_steps: list[PlanStep] = []
    citations: list[Citation] = []      # provenance for the authored plan (from research)
```

Validation mirrors `Criterion.validate_contract`: every `when` is run through
`rules.validate_rule(when, facts)`, every fact is in `fact_registry()`, every `form_id`
resolves to a shipped template. A plan that references a missing form or an unknown fact
fails to load — same fail-closed posture as policies.

## New: the interpreter (the "function you call")

```python
# app/forms/plan_engine.py

class FormPlanResult(BaseModel):
    program_id: str
    plan_version: str
    applies: bool
    form_ids: list[str]
    documents: list[str]
    next_steps: list[str]
    citations: list[Citation]

def determine_forms(profile: CaseProfile, program_id: str) -> FormPlanResult:
    plan = load_form_plan(program_id)
    passes = lambda g: g.when is None or _gate(profile, g)
    return FormPlanResult(
        program_id=plan.program_id, plan_version=plan.plan_version,
        applies=(plan.applies_when is None or _gate_expr(profile, plan.applies_when, plan.applies_facts)),
        form_ids=[f.form_id for f in plan.forms if passes(f)],
        documents=[d.doc_id for d in plan.documents if passes(d)],
        next_steps=[s.text for s in plan.next_steps if passes(s)],
        citations=plan.citations,
    )
```

`_gate` resolves each declared fact with `known_fact(profile, path)` and calls
`evaluate_rule`. A gate whose facts are unknown is treated as **not passing** for optional
items and **passing** for always-required items — i.e. unknown never silently drops a
mandatory form. (Exact unknown-handling spelled out in the implementation task; it matches
the engine's conservative stance.)

Pure, deterministic, no network. This is the callable you wanted.

## Contract change (the load-bearing decision)

`EligibilityResult` (`cases/models.py`) **drops** `required_documents`, `next_steps`,
`missing_info` — these are form-plan concerns. It keeps the verdict: `confidence`, `status`,
`match_level`, `rationale`, `roadblocks`, `sources`, `citations`, `followups`.

`FormReadiness` is subsumed by `FormPlanResult` and removed.

`applications/routes.py` stops reading doc/step fields off `eligibility` and calls
`determine_forms(profile, program)` instead:

```python
plan = determine_forms(profile, program_name)
...
"form_ids": plan.form_ids,          # was get_program_forms(program_name)
"required_documents": plan.documents,
"next_steps": plan.next_steps,
"has_forms": bool(plan.form_ids),
```

`program_is_active()` and the static `PROGRAM_FORMS` are deleted; `plan.applies` and
`plan.form_ids` replace them.

**Frontend `ApplicationEntry`** keeps the same field names (`form_ids`,
`required_documents`, `next_steps`), so the UI does not change. Only their *source* moves.
This keeps the blast radius on the backend.

## Authoring: where the research agents fit

The research agents (`eligibility/agents/research.py`) become the **drafting tool** for
`FormPlan`, not a runtime dependency. A research run proposes, per program, the forms +
their `when` gates + source documents + next steps + citations. A human reviews it and
commits `data/form_plans/<program>.json`, versioned by `plan_version` — the same
author-review-commit loop that produced `data/program_policies/ihss.json`. Runtime never
calls a model; it reads committed data. This preserves determinism and auditability and
keeps token cost out of the request path.

## Who collects which facts (the two-layer contract)

Facts a gate reads are collected in exactly one of two places, never both, and intake
questions are never re-asked:

- **Intake** collects facts that (a) paint the complete eligibility picture and (b) are
  shared across every program funnel. These are asked once and reused everywhere.
  `intake_shared_facts()` (`app/forms/collectable_facts.py`) is the single definition,
  derived from the intake answer→profile projection.
- **A program's application questions** collect only what intake did not: the fields needed
  to autofill that program's forms, and any **program-specific** gate fact. A gate fact
  intake does not share is declared on the plan item via `ask` (a `GateQuestion` naming the
  canonical fact it writes), so the program flow collects it without touching intake.

Enforcement (`FormPlan.validate_structure`): every gate fact must be either intake-shared
or covered by an `ask`. A plan that gates on a fact that is neither fails to load. This
makes the invariant structural — by the end of intake + the program's own questions, every
gate fact is knowable, with no intake question ever repeated.

For IHSS today, all four gate facts (`state`, `relationship`, `medicaid_status`,
`care_needs`) are intake-shared, so the plan needs no `ask` and the application questions
add only form-autofill fields.

## Migration / rollout

1. Add `FormPlan` model + loader + `determine_forms` interpreter, reusing `rules.py`.
2. Author `data/form_plans/ihss.json` from a research draft (worked example).
3. Wire `routes.py` to `determine_forms`; keep `PROGRAM_FORMS` temporarily as a fallback
   for programs without a plan yet, so nothing regresses mid-migration.
4. Author the remaining programs' plans; delete `PROGRAM_FORMS` and `program_is_active`.
5. Trim `EligibilityResult`; delete `FormReadiness`; update the eligibility specialist prompt
   to stop emitting doc/step fields.

Steps 1–3 are safe and incremental (fallback keeps old behaviour). Steps 4–5 are the
contract cut, done once every program has a plan.

## Why this is the right cut

- One concept per module: `policy.py`/`engine.py` = qualify; `plan.py`/`plan_engine.py` =
  packet. Neither leaks into the other.
- Gates live in **one** place (authored data) through **one** evaluator (`rules.py`), not
  three (LLM side-effect, static dict, imperative `program_is_active`).
- Form determination is a pure function over committed data — callable, testable,
  deterministic, auditable — which is the stated goal.
- Research stays an authoring tool, off the request path.
