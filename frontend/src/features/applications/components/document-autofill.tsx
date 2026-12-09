"use client";

import { AlertCircle, CheckCircle2, FileText, Loader2 } from "lucide-react";
import { useId } from "react";
import type { AppDocument } from "@/features/applications/use-application-flow";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

function status(d: AppDocument): string {
  if (d.status === "reading") return "Reading…";
  if (d.status === "failed") return d.message;
  if (!d.filled && !d.kept) return "No answers found in this document. You can enter them yourself.";
  const filled = d.filled ? `Filled in ${plural(d.filled, "answer")}. Check each one as you go.` : "";
  const kept = d.kept ? ` ${plural(d.kept, "answer")} you'd already given ${d.kept === 1 ? "was" : "were"} left as is.` : "";
  return (filled + kept).trim();
}

/** What uploaded documents filled in. Uploads happen per document in the side panel. */
export function DocumentAutofill({ documents }: { documents: AppDocument[] }) {
  const headingId = useId();
  if (!documents.length) return null;
  return (
    <section aria-labelledby={headingId} className="space-y-3">
      <div className="space-y-1">
        <h3 id={headingId} className="text-xl">Autofill from your documents</h3>
        <p className="text-sm text-muted-foreground">You can check and change every filled answer on the next pages.</p>
      </div>
      <ul aria-label="Your documents" aria-live="polite" className="divide-y rounded-lg border bg-card text-sm text-muted-foreground">
        {documents.map((d) => (
          <li key={d.id} className="flex items-start gap-3 px-3 py-2">
            {d.status === "reading" ? <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin" aria-hidden="true" />
              : d.status === "failed" ? <AlertCircle className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden="true" />
              : d.filled ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" />
              : <FileText className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}
            <div className="min-w-0 flex-1">
              <p className="truncate text-foreground">{d.name}</p>
              <p className={d.status === "failed" ? "text-destructive" : ""}>{status(d)}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
