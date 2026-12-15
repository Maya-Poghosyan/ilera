import type { Answers } from "@/features/intake/schema";
import type { AppQuestion } from "@/features/applications/types";

// Older API versions still send the original SOC 295 questions to resumed applications.
function normalizeQuestion(q: AppQuestion): AppQuestion | null {
  if (q.form_id?.toLowerCase() !== "soc-295") return q;
  switch (q.field_id) {
    case "application_details.date_of_application":
    case "application_details.case_number":
      return null;
    case "recipient_social_security_number.ssn": {
      const label = "Full 9-digit Social Security number";
      return { ...q, group_prompt: label, text: label, why_this_matters: "" };
    }
    case "applicant_contact.telephone":
      return { ...q, text: "Telephone number with area code", why_this_matters: "" };
  }
  if (/^(Describe the county support|Only complete this if you selected County Support|Enter the 4-digit RAN|Choose the single option that applies)/.test(q.why_this_matters ?? "")) {
    return { ...q, why_this_matters: "" };
  }
  return q;
}

/** The inputs the backend put under one `group_id`: one thing a person knows. */
function groupQuestions(questions: AppQuestion[]): AppQuestion[][] {
  const groups: AppQuestion[][] = [];
  for (const raw of questions) {
    const question = normalizeQuestion(raw);
    if (!question) continue;
    const last = groups[groups.length - 1];
    if (last && question.group_id && last[0].group_id === question.group_id) {
      last.push(question);
    } else {
      groups.push([question]);
    }
  }
  return groups;
}

const INPUTS_PER_SCREEN = 6;

// Generic input labels that repeat the answer control instead of naming a question:
// a Yes/No group prints "Yes or No" above its two buttons, a select prints "Select one".
const GENERIC_INPUT_LABELS = new Set([
  "yes or no",
  "yes/no",
  "yes / no",
  "select one",
  "select",
  "choose one",
  "choose one:",
  "answer",
  "select action",
]);

/**
 * Whether a single-input group's input label is redundant with its prompt.
 *
 * These forms carry the real question in the group prompt ("Is the patient a family
 * member?") and give the lone input a filler label ("Yes or No"). Rendered as-is the
 * screen stutters: the question, then a generic label, then the buttons. When a group
 * has exactly one input and that input's label adds nothing — it is generic, empty, or
 * just repeats the prompt — the label is dropped so the prompt stands alone.
 */
export function inputLabelIsRedundant(group: AppQuestion[]): boolean {
  if (group.length !== 1) return false;
  const only = group[0];
  if (!only.group_prompt) return false;
  const label = (only.text ?? "").trim().toLowerCase();
  if (!label) return true;
  if (GENERIC_INPUT_LABELS.has(label)) return true;
  return label === only.group_prompt.trim().toLowerCase();
}

/**
 * Groups gathered onto screens, so a yes/no question doesn't get a page to itself.
 *
 * Neighbouring groups come from the same part of the form, so they read as one short
 * page of related questions. The packing is done before any answers are given and
 * never changes, so answering something can't shuffle the screens underneath you.
 */
function toScreens(groups: AppQuestion[][]): AppQuestion[][][] {
  const screens: AppQuestion[][][] = [];
  for (const group of groups) {
    const isStandalone = Boolean(group[0]?.standalone);
    const last = screens[screens.length - 1];
    const lastStandalone = Boolean(last?.[0]?.[0]?.standalone);
    const filled = last?.reduce((n, g) => n + g.length, 0) ?? 0;
    if (!isStandalone && !lastStandalone && last && filled + group.length <= INPUTS_PER_SCREEN) {
      last.push(group);
    } else {
      screens.push([group]);
    }
  }
  return screens;
}

function clauseApplies(
  clause: string,
  answers: Answers,
  byId: Map<string, AppQuestion>,
  seen: Set<string>,
  fallbackIfUnknown: boolean,
): boolean {
  const match = /^\s*([\w.]+)\s*(==|!=)\s*(.+?)\s*$/.exec(clause);
  if (!match) return true;
  const [, path, op, rawExpected] = match;
  if (seen.has(path)) return false;
  const answer = answers[path];
  if (answer == null || answer === "" || (Array.isArray(answer) && !answer.length)) {
    return byId.has(path) ? false : fallbackIfUnknown;
  }
  const expected = rawExpected.replace(/^['"]|['"]$/g, "").toLowerCase();
  const matches = (Array.isArray(answer) ? answer : [answer]).some(v => String(v).toLowerCase() === expected);
  if (matches !== (op === "==")) return false;
  const parent = byId.get(path);
  if (!parent) return true;
  const nextSeen = new Set(seen);
  nextSeen.add(path);
  return shouldAskSeen(parent, answers, byId, nextSeen);
}

/** Follow the whole chain so a saved answer in a hidden section cannot reopen its children. */
function shouldAskSeen(
  question: AppQuestion,
  answers: Answers,
  byId: Map<string, AppQuestion>,
  seen: Set<string>,
): boolean {
  const condition = question.ask_when?.trim();
  if (!condition) return true;
  const clauses = condition.split(/\s+or\s+/i);
  const paths = clauses.map(c => /^\s*([\w.]+)\s*(?:==|!=)/.exec(c)?.[1]).filter((p): p is string => Boolean(p));
  if (!paths.length) return true;
  const anyKnown = paths.some(p => byId.has(p) || (answers[p] != null && answers[p] !== ""));
  if (!anyKnown) return true;
  return clauses.some(c => clauseApplies(c, answers, byId, seen, clauses.length === 1));
}

function shouldAsk(question: AppQuestion, answers: Answers, byId: Map<string, AppQuestion>): boolean {
  return shouldAskSeen(question, answers, byId, new Set());
}

export function visibleScreens(questions: AppQuestion[], answers: Answers): AppQuestion[][][] {
  const byId = new Map(questions.map(q => [q.field_id, q]));
  return toScreens(groupQuestions(questions.filter(q => !q.prefilled)))
    .map(screen => screen.map(group => group.filter(q => shouldAsk(q, answers, byId))).filter(group => group.length))
    .filter(screen => screen.length);
}
