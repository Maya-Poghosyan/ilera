import type { Answers } from "@/features/intake/schema";

// Responses and the current card are saved automatically on this browser.
const DRAFT_KEY = "ilera_intake_draft";

// Never written to localStorage: SSNs are sealed server-side and must not sit in plaintext on
// the device. They stay in in-memory state and travel to the server (over TLS) at submit only.
const NEVER_DRAFTED = new Set(["recipient.ssn", "caregiver.ssn"]);

function withoutSensitive(answers: Answers): Answers {
  const safe: Answers = {};
  for (const [key, value] of Object.entries(answers)) {
    if (!NEVER_DRAFTED.has(key)) safe[key] = value;
  }
  return safe;
}

export interface Draft {
  answers: Answers;
  questionId: string | null;
  version?: string;
  review?: boolean;
}

export function readDraft(): Draft | null {
  try {
    const raw = localStorage.getItem(DRAFT_KEY);
    if (!raw) return null;
    const draft = JSON.parse(raw) as Draft;
    if (!draft.answers || Object.keys(draft.answers).length === 0) return null;
    return { answers: draft.answers, questionId: draft.questionId ?? null, version: draft.version, review: draft.review === true };
  } catch {
    return null;
  }
}

/** Saves a draft with answers, clears an empty one. SSNs are stripped before storage.
 * Throws when storage is unavailable. */
export function writeDraft(draft: Draft): "saved" | "cleared" {
  const answers = withoutSensitive(draft.answers);
  if (Object.keys(answers).length) {
    localStorage.setItem(DRAFT_KEY, JSON.stringify({ ...draft, answers }));
    return "saved";
  }
  localStorage.removeItem(DRAFT_KEY);
  return "cleared";
}

/** Throws when storage is unavailable. */
export function clearDraft(): void {
  localStorage.removeItem(DRAFT_KEY);
}
