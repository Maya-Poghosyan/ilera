import Link from "next/link";
import { ArrowUpRight, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { APP_STATUS_LABELS, STAGE_LABELS, applicationSteps, type ApplicationEntry } from "@/features/applications/types";
import { PROGRAM_BENEFITS, PROGRAM_WEBSITES } from "@/features/cases/program-benefits";
import type { EligibilityStatus } from "@/features/cases/types";

const MATCH_LABELS: Record<EligibilityStatus, string> = {
  likely: "Likely",
  possible: "Moderate",
  unlikely: "Unlikely",
  needs_info: "Information Needed",
};

export const APPLICATION_GROUPS = {
  likely: "Likely matches",
  needs_info: "More information needed",
  unlikely: "Unlikely matches",
  archived: "Archived",
};
export type ApplicationGroup = keyof typeof APPLICATION_GROUPS;

export const EMPTY_GROUP_MESSAGES: Record<ApplicationGroup, string> = {
  likely: "No likely matches.",
  needs_info: "No programs need more information.",
  unlikely: "No unlikely matches.",
  archived: "No archived applications.",
};

export function applicationGroup(app: ApplicationEntry): ApplicationGroup {
  if (app.determination || ["archived", "accepted", "denied"].includes(app.status)) return "archived";
  if (app.eligibility_status === "unlikely" || app.eligibility_status === "needs_info") return app.eligibility_status;
  return "likely";
}

const FINISHED_STATUSES = ["completed", "pending_determination", "accepted", "denied", "archived"];

/** Segmented bar: one segment per step, filled up to the current one. */
function StepProgress({ app }: { app: ApplicationEntry }) {
  const steps = applicationSteps(app.has_forms);
  const done = FINISHED_STATUSES.includes(app.status) ? steps.length : Math.max(steps.indexOf(app.stage), 0) + 1;
  return (
    <div role="progressbar" aria-label={`${app.program} progress`} aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={done}
      aria-valuetext={`Step ${done} of ${steps.length}`} className="space-y-1.5">
      <div className="flex gap-1">
        {steps.map((s, i) => (
          <span key={s} className={`h-1.5 flex-1 rounded-full ${i < done ? "bg-primary" : "bg-muted"}`} />
        ))}
      </div>
      <p className="text-xs text-muted-foreground">Step {done} of {steps.length}</p>
    </div>
  );
}

export function ApplicationList({ apps, caseId, onStart }: {
  apps: ApplicationEntry[];
  caseId?: string | null;
  onStart: (program: string) => void;
}) {
  return (
    <div className="divide-y rounded-lg border bg-card">
      {apps.map((app) => {
        const match = app.eligibility_status ?? "needs_info";
        const decision = app.determination ?? (app.status === "accepted" ? "approved" : app.status === "denied" ? "denied" : null);
        return (
          <details key={app.program} className="px-4 py-3">
            <summary className="cursor-pointer font-sans text-lg font-medium text-primary">
              {app.program}{decision && ` (${decision})`}
            </summary>
            <div className="space-y-4 pt-3">
              {(applicationGroup(app) === "likely" || app.status !== "open") && (
                <>
                  <StepProgress app={app} />
                  <Button variant="outline" size="sm" aria-label={`Open ${app.program} application`} onClick={() => onStart(app.program)}>
                    Open <ArrowUpRight aria-hidden="true" />
                  </Button>
                </>
              )}
              {(match === "unlikely" || match === "needs_info") && caseId && (
                <Button variant="outline" size="sm" render={<Link href={`/eligibility/${caseId}#eligibility-follow-up`} />}>
                  Review eligibility
                </Button>
              )}
              {PROGRAM_WEBSITES[app.program] && (
                <a href={PROGRAM_WEBSITES[app.program]} target="_blank" rel="noopener noreferrer"
                  className="block w-fit text-sm text-muted-foreground underline underline-offset-2 hover:text-primary">
                  Official website<span className="sr-only"> for {app.program} (opens in a new tab)</span>
                </a>
              )}
              <ul className="space-y-3 [&_strong]:text-primary">
                {PROGRAM_BENEFITS[app.program] && <li><strong>Program Overview</strong> <span className="ml-2">{PROGRAM_BENEFITS[app.program]}</span></li>}
                <li>
                  <strong>Program Match Level</strong>
                  <span className="ml-2 inline-flex items-center gap-1.5">
                    {match === "needs_info" && <TriangleAlert aria-hidden="true" className="size-4 text-amber-600" />}
                    {MATCH_LABELS[match]}
                  </span>
                </li>
                {(applicationGroup(app) === "likely" || app.status !== "open") && <li><strong>Stage</strong> <span className="ml-2">{FINISHED_STATUSES.includes(app.status) ? APP_STATUS_LABELS[app.status] : STAGE_LABELS[app.stage]}</span></li>}
              </ul>
            </div>
          </details>
        );
      })}
    </div>
  );
}
