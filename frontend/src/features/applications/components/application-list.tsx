import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { APP_STATUS_LABELS, STEP_LABELS, applicationSteps, type ApplicationEntry } from "@/features/applications/types";
import { PROGRAM_BENEFIT_POINTS, PROGRAM_WEBSITES, programDisplayName } from "@/features/cases/program-benefits";
export const APPLICATION_GROUPS = {
  likely: "Likely matches",
  unlikely: "Unlikely matches",
  archived: "Archived",
};
export type ApplicationGroup = keyof typeof APPLICATION_GROUPS;

export const EMPTY_GROUP_MESSAGES: Record<ApplicationGroup, string> = {
  likely: "No likely matches.",
  unlikely: "No unlikely matches.",
  archived: "No archived applications.",
};

export function applicationGroup(app: ApplicationEntry): ApplicationGroup {
  if (app.determination || ["archived", "accepted", "denied"].includes(app.status)) return "archived";
  return app.eligibility_status === "unlikely" ? "unlikely" : "likely";
}

const openButtonClass = "font-sans text-sm hover:bg-primary hover:text-white focus-visible:bg-primary focus-visible:text-white";
const FINISHED_STATUSES = ["completed", "pending_determination", "accepted", "denied", "archived"];

/** Segmented bar: one segment per step, filled up to `done` (with optional `currentProgress` inside the active segment). */
export function StepSegments({ steps, done, label, valueText, currentProgress }: {
  steps: string[];
  done: number;
  label: string;
  valueText?: string;
  currentProgress?: number;
}) {
  return (
    <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={done}
      aria-valuetext={valueText} className="flex gap-2">
      {steps.map((s, i) => {
        const isPartial = i === done - 1 && currentProgress !== undefined;
        if (isPartial) {
          const pct = Math.max(0, Math.min(100, currentProgress * 100));
          return (
            <span key={s} className="relative h-2 flex-1 overflow-hidden rounded-full bg-primary/15">
              <span className="block h-full rounded-full bg-primary transition-[width] duration-200" style={{ width: `${pct}%` }} />
            </span>
          );
        }
        return (
          <span key={s} className={`h-2 flex-1 rounded-full ${i < done ? "bg-primary" : "bg-primary/15"}`} />
        );
      })}
    </div>
  );
}

/** Segmented bar with its current step label below. */
function StepProgress({ app }: { app: ApplicationEntry }) {
  const steps = applicationSteps(app.has_forms);
  const done = FINISHED_STATUSES.includes(app.status) ? steps.length : Math.max(steps.indexOf(app.stage), 0) + 1;
  const stepLabel = FINISHED_STATUSES.includes(app.status) ? APP_STATUS_LABELS[app.status] : STEP_LABELS[steps[done - 1]];
  const progressText = `Step ${done} of ${steps.length}: ${stepLabel}`;
  return (
    <div className="space-y-2">
      <StepSegments steps={steps} done={done} label={`${app.program} progress`} valueText={progressText} />
      <p className="text-base font-medium text-foreground">{progressText}</p>
    </div>
  );
}

export function ApplicationList({ apps, caseId }: {
  apps: ApplicationEntry[];
  caseId?: string | null;
}) {
  return (
    <div className="grid items-start gap-4 xl:grid-cols-2">
      {apps.map((app) => {
        const displayName = programDisplayName(app.program);
        const match = app.eligibility_status ?? "needs_info";
        const decision = app.determination ?? (app.status === "accepted" ? "approved" : app.status === "denied" ? "denied" : null);
        const canOpen = match === "likely" || match === "possible" || app.status !== "open";
        return (
          <Card key={app.program} className="gap-2.5 [--card-spacing:--spacing(4)] sm:[--card-spacing:--spacing(5)]">
            <CardHeader className="items-center gap-x-3 gap-y-0">
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <CardTitle className="font-heading text-2xl leading-tight text-primary">
                  {displayName}{decision && ` (${decision})`}
                </CardTitle>
                {PROGRAM_WEBSITES[app.program] && (
                  <a href={PROGRAM_WEBSITES[app.program]} target="_blank" rel="noopener noreferrer"
                    className="text-sm text-muted-foreground underline underline-offset-2 hover:text-primary">
                    Official website<span className="sr-only"> for {displayName} (opens in a new tab)</span>
                  </a>
                )}
              </div>
              {(canOpen || caseId) && (
                <CardAction className="row-span-1 self-center">
                  <Button variant="outline" className={openButtonClass}
                    aria-label={`Open ${displayName} in a new tab`}
                    render={<Link target="_blank" rel="noopener noreferrer" href={canOpen
                      ? `/dashboard/applications?program=${encodeURIComponent(app.program)}`
                      : `/eligibility/${caseId}${match === "needs_info" ? "#eligibility-follow-up" : ""}`} />}>
                    Open <ArrowUpRight aria-hidden="true" />
                  </Button>
                </CardAction>
              )}
            </CardHeader>
            <CardContent className="space-y-1.5">
              {canOpen && <StepProgress app={app} />}
              {PROGRAM_BENEFIT_POINTS[app.program] && (
                <ul className="list-none space-y-1 text-sm leading-snug">
                  {PROGRAM_BENEFIT_POINTS[app.program].map((point) => <li key={point}>{point}</li>)}
                </ul>
              )}
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
