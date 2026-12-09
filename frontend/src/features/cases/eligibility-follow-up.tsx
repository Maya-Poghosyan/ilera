import { useEffect, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { US_STATES } from "@/features/intake/schema";

type Task = {
  id: string;
  state: string;
  profile_path: string;
  title: string;
  description: string;
  primary_program_id: string;
  related_program_ids: string[];
  input_schema: { type: string; enum?: string[] };
  methods: { kind: "manual_entry" | "targeted_question"; label: string }[];
};

type Assessment = {
  fact_revision: number;
  task_revision: number;
  tasks: Task[];
};

export function EligibilityFollowUp({ caseId, programIds, onSaved }: { caseId: string; programIds: string[]; onSaved: () => void }) {
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const endpoint = `/api/eligibility-resolution/${caseId}`;

  useEffect(() => {
    const controller = new AbortController();
    fetch(endpoint, { signal: controller.signal }).then(async (response) => {
      if (!response.ok) throw new Error();
      setAssessment(await response.json());
    }).catch(() => {
      if (!controller.signal.aborted) setError("Could not load eligibility questions.");
    });
    return () => controller.abort();
  }, [endpoint]);

  async function save(event: FormEvent, task: Task) {
    event.preventDefault();
    if (!assessment || saving) return;
    const answer = answers[task.id]?.trim();
    if (!answer) return;
    setSaving(true);
    setError("");
    try {
      const response = await fetch(`${endpoint}/tasks/${task.id}/result`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          idempotency_key: crypto.randomUUID(),
          expected_fact_revision: assessment.fact_revision,
          expected_task_revision: assessment.task_revision,
          method: task.methods[0].kind,
          value: task.input_schema.type === "array" ? answer.split("\n").map((item) => item.trim()).filter(Boolean) : answer,
        }),
      });
      if (response.status === 409) {
        const latest = await fetch(endpoint);
        if (latest.ok) setAssessment(await latest.json());
        setError("Your eligibility questions changed. Please review them and try again.");
        return;
      }
      if (!response.ok) throw new Error();
      setAssessment(await response.json());
      setSaved(true);
      onSaved();
    } catch {
      setError("Could not save your answer. Please try again.");
    } finally {
      setSaving(false);
    }
  }

  const tasks = assessment?.tasks.filter((task) =>
    ["available", "deferred"].includes(task.state) &&
    [task.primary_program_id, ...task.related_program_ids].some((id) => programIds.includes(id)) &&
    ["string", "array"].includes(task.input_schema.type)
  ) ?? [];
  if (!tasks.length && !error && !saved) return null;

  return (
    <section id="eligibility-follow-up" className="space-y-4 rounded-xl border bg-card p-5">
      <h2 className="font-heading text-xl">Eligibility questions</h2>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {saved && <p role="status" className="text-sm text-muted-foreground">Answer saved. {tasks.length ? "" : "You’ve answered the available eligibility questions."}</p>}
      {tasks.map((task) => {
        const options = task.profile_path === "care_recipient.state" ? US_STATES : task.input_schema.enum?.filter(Boolean);
        const value = answers[task.id] ?? "";
        const onChange = (next: string) => setAnswers((prev) => ({ ...prev, [task.id]: next }));
        return (
          <form key={task.id} onSubmit={(event) => void save(event, task)} className="space-y-2 border-t pt-4">
            <label htmlFor={task.id} className="block font-medium">{task.title}</label>
            <p id={`${task.id}-hint`} className="text-sm text-muted-foreground">{task.description}</p>
            {options ? (
              <select id={task.id} aria-describedby={`${task.id}-hint`} className="block w-full rounded-md border bg-background p-2" required value={value} onChange={(e) => onChange(e.target.value)}>
                <option value="">Select an answer</option>
                {options.map((option) => <option key={option} value={option}>{option}</option>)}
              </select>
            ) : task.input_schema.type === "array" ? (
              <textarea id={task.id} aria-describedby={`${task.id}-hint`} className="block w-full rounded-md border bg-background p-2" placeholder="Enter one item per line" required value={value} onChange={(e) => onChange(e.target.value)} />
            ) : (
              <Input id={task.id} aria-describedby={`${task.id}-hint`} required value={value} onChange={(e) => onChange(e.target.value)} />
            )}
            <Button type="submit" size="sm" disabled={saving || !value.trim()}>Save answer</Button>
          </form>
        );
      })}
    </section>
  );
}
