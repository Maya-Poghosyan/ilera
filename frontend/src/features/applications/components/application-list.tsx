import Link from "next/link";
import { UncurlingArrow } from "@/components/uncurling-arrow";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { APP_STATUS_LABELS, STEP_LABELS, applicationSteps, type ApplicationEntry } from "@/features/applications/types";
import { PROGRAM_BENEFIT_POINTS, PROGRAM_WEBSITES } from "@/features/cases/program-benefits";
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

const openButtonClass = "font-heading text-lg hover:bg-primary hover:pr-7 hover:text-white focus-visible:bg-primary focus-visible:text-white";
const FINISHED_STATUSES = ["completed", "pending_determination", "accepted", "denied", "archived"];

/** Segmented bar: one segment per step, filled up to the current one. */
function StepProgress({ app }: { app: ApplicationEntry }) {
  const steps = applicationSteps(app.has_forms);
  const done = FINISHED_STATUSES.includes(app.status) ? steps.length : Math.max(steps.indexOf(app.stage), 0) + 1;
  const stepLabel = FINISHED_STATUSES.includes(app.status) ? APP_STATUS_LABELS[app.status] : STEP_LABELS[steps[done - 1]];
  const progressText = `Step ${done} of ${steps.length}: ${stepLabel}`;
  return (
    <div role="progressbar" aria-label={`${app.program} progress`} aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={done}
      aria-valuetext={progressText} className="space-y-1.5">
      <div className="flex gap-1">
        {steps.map((s, i) => (
          <span key={s} className={`h-1.5 flex-1 rounded-full ${i < done ? "bg-primary" : "bg-muted"}`} />
        ))}
      </div>
      <p className="text-base font-medium text-black">{progressText}</p>
    </div>
  );
}

export function ApplicationList({ apps, caseId, onStart }: {
  apps: ApplicationEntry[];
  caseId?: string | null;
  onStart: (program: string) => void;
}) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {apps.map((app) => {
        const match = app.eligibility_status ?? "needs_info";
        const decision = app.determination ?? (app.status === "accepted" ? "approved" : app.status === "denied" ? "denied" : null);
        const canOpen = match === "likely" || match === "possible" || app.status !== "open";
        return (
          <Card key={app.program} className="gap-4 [--card-spacing:--spacing(5)]">
            <CardHeader className="gap-3">
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <CardTitle className="font-heading text-2xl leading-tight text-primary sm:text-3xl">
                  {app.program}{decision && ` (${decision})`}
                </CardTitle>
                {PROGRAM_WEBSITES[app.program] && (
                  <a href={PROGRAM_WEBSITES[app.program]} target="_blank" rel="noopener noreferrer"
                    className="text-sm text-muted-foreground underline underline-offset-2 hover:text-primary">
                    Official website<span className="sr-only"> for {app.program} (opens in a new tab)</span>
                  </a>
                )}
              </div>
              <CardAction className="flex min-w-27 justify-end">
                {canOpen ? (
                  <Button variant="outline" className={openButtonClass} aria-label={`Open ${app.program} application`} onClick={() => onStart(app.program)}>
                    Open <UncurlingArrow />
                  </Button>
                ) : caseId && (
                  <Button variant="outline" className={openButtonClass} aria-label={`Open ${app.program} eligibility`}
                    render={<Link href={`/eligibility/${caseId}${match === "needs_info" ? "#eligibility-follow-up" : ""}`} />}>
                    Open <UncurlingArrow />
                  </Button>
                )}
              </CardAction>
            </CardHeader>
            <CardContent className="space-y-3">
              {canOpen && <StepProgress app={app} />}
              {PROGRAM_BENEFIT_POINTS[app.program] && (
                <ul className="list-none space-y-1.5 text-sm leading-relaxed">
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
