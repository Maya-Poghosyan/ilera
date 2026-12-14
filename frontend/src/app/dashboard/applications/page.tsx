"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ArrowLeft, ChevronDown, ChevronLeft, ChevronRight, Download } from "lucide-react";
import type { ReactNode } from "react";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useCaseId } from "@/features/accounts/auth-context";
import { APPLICATION_GROUPS, ApplicationList, EMPTY_GROUP_MESSAGES, StepSegments, applicationGroup, type ApplicationGroup } from "@/features/applications/components/application-list";
import { ApprovalForm } from "@/features/applications/components/approval-form";
import { DocumentChecklist, type ChecklistItem } from "@/features/applications/components/document-checklist";
import { DocumentSidebar, needsReview } from "@/features/applications/components/document-sidebar";
import { guideFor, immigrationStatusBlurb, optionalAutofillDocuments, SUBMISSION_DOCUMENT_GUIDANCE, type DocumentGuide } from "@/features/applications/document-guide";
import { QuestionScreen } from "@/features/applications/components/question-screen";
import { programDisplayName } from "@/features/cases/program-benefits";
import { APP_STATUS_LABELS, STEP_LABELS, applicationSteps, type ApplicationStep, type ApprovalDetails, type AppStatus } from "@/features/applications/types";
import { useApplicationFlow } from "@/features/applications/use-application-flow";

/** Brings a message into view when it appears. */
const scrollToMessage = (element: HTMLElement | null) => element?.scrollIntoView({ block: "center" });

function StepArrow({ direction, ariaLabel, title, disabled, onClick }: {
  direction: "previous" | "next";
  ariaLabel: string;
  title: string;
  disabled: boolean;
  onClick: () => void;
}) {
  const Icon = direction === "previous" ? ChevronLeft : ChevronRight;
  return (
    <button type="button" disabled={disabled} onClick={onClick}
      title={title}
      aria-label={ariaLabel}
      className="group flex w-full flex-col items-center justify-center rounded-lg p-2 text-center text-sm text-muted-foreground transition-colors hover:text-primary disabled:opacity-50">
      <span className="flex size-12 items-center justify-center rounded-full border border-border bg-card transition-colors group-hover:border-primary">
        <Icon aria-hidden="true" className="size-6" />
      </span>
    </button>
  );
}

/** One application step, with the way back to the list and arrows to the neighbouring steps or question pages. */
function StepLayout({ flow, program, step, suspendArrows = false, children }: {
  flow: ReturnType<typeof useApplicationFlow>;
  program: string;
  step: ApplicationStep;
  suspendArrows?: boolean;
  children: ReactNode;
}) {
  const sections = applicationSteps(flow.activeApp?.has_forms ?? false);
  const sectionIndex = Math.max(0, sections.indexOf(step));
  const hasPrevPage = step === "update_information" && flow.stepIndex > 0;
  const hasNextPage = step === "update_information" && flow.screens.length > 0 && flow.stepIndex < flow.screens.length - 1;
  const canGoPrev = (hasPrevPage || Boolean(flow.previousStep)) && !flow.busy;
  const nextDisabled = flow.busy || flow.readingDocuments || (step === "follow_up" && !flow.stepComplete);
  const canGoNext = (hasNextPage || Boolean(flow.nextStep)) && !nextDisabled;

  useEffect(() => {
    if (suspendArrows) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable='true'], [role='combobox'], [role='listbox'], [role='slider']")) {
        return;
      }
      if (event.key === "ArrowLeft" && canGoPrev) {
        event.preventDefault();
        flow.goToPreviousStep();
      } else if (event.key === "ArrowRight" && canGoNext) {
        event.preventDefault();
        flow.goToNextStep();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [suspendArrows, canGoPrev, canGoNext, flow]);

  const showQuestionRange = step === "update_information" && flow.screens.length > 0;
  let rangeText = "";
  if (showQuestionRange) {
    const before = flow.screens.slice(0, flow.stepIndex).reduce((sum, s) => sum + s.flat().length, 0);
    const onPage = flow.currentScreen.flat().length;
    const total = flow.screens.reduce((sum, s) => sum + s.flat().length, 0);
    if (total > 0 && onPage > 0) {
      const start = before + 1;
      const end = before + onPage;
      rangeText = start === end ? `(${start}/${total})` : `(${start}-${end}/${total})`;
    }
  }

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <div className="flex items-center justify-between gap-4">
          <Button variant="ghost" size="lg" className="-ml-3 -mt-2 text-base" disabled={flow.busy} onClick={flow.close}>
            <ArrowLeft aria-hidden="true" className="size-5" /> Applications
          </Button>
          <span className="text-sm font-medium text-muted-foreground">
            {programDisplayName(program)}
          </span>
        </div>
        <StepSegments
          steps={sections}
          done={sectionIndex + 1}
          currentProgress={showQuestionRange ? (flow.stepIndex + 1) / flow.screens.length : undefined}
          label="Application progress"
          valueText={`Step ${sectionIndex + 1} of ${sections.length}: ${STEP_LABELS[step]}${rangeText ? ` ${rangeText}` : ""}`}
        />
      </div>
      <div className="grid grid-cols-2 items-start gap-4 pt-1 sm:grid-cols-[8rem_minmax(0,1fr)_8rem] sm:gap-6">
        <div className="col-start-1 row-start-1">
          {(hasPrevPage || flow.previousStep) && (
            <StepArrow
              direction="previous"
              ariaLabel={hasPrevPage ? "Previous page" : `Previous section ${STEP_LABELS[flow.previousStep!]}`}
              title={hasPrevPage ? `Questions ${flow.stepIndex} of ${flow.screens.length}` : STEP_LABELS[flow.previousStep!]}
              disabled={!canGoPrev}
              onClick={flow.goToPreviousStep}
            />
          )}
        </div>
        <div className={`col-span-2 mx-auto w-full max-w-4xl sm:col-span-1 sm:col-start-2 sm:row-start-1 ${step === "update_information" ? "space-y-3" : step === "gather_documents" ? "space-y-4" : "space-y-6"}`}>
          <h1 className="page-title">
            Step {sectionIndex + 1} of {sections.length}: {STEP_LABELS[step]}
            {rangeText && <span className="ml-2 font-sans text-base font-normal text-muted-foreground">{rangeText}</span>}
          </h1>
          {children}
        </div>
        <div className="col-start-2 row-start-1 sm:col-start-3">
          {(hasNextPage || flow.nextStep) && (
            <StepArrow
              direction="next"
              ariaLabel={hasNextPage ? "Next page" : `Next section ${STEP_LABELS[flow.nextStep!]}`}
              title={hasNextPage ? `Questions ${flow.stepIndex + 2} of ${flow.screens.length}` : STEP_LABELS[flow.nextStep!]}
              disabled={!canGoNext}
              onClick={flow.goToNextStep}
            />
          )}
        </div>
      </div>
    </div>
  );
}

export default function ApplicationsPage() {
  const caseId = useCaseId();
  const [expanded, setExpanded] = useState<Set<ApplicationGroup>>(() => new Set(["likely"]));
  const f = useApplicationFlow(caseId);
  const toggle = (group: ApplicationGroup, open: boolean) => setExpanded((prev) => {
    const next = new Set(prev);
    if (open) next.add(group); else next.delete(group);
    return next;
  });
  // Expands the section an updated application lands in, so it stays in view.
  const updateStatus = (status: AppStatus | "restore", details?: ApprovalDetails) =>
    f.updateStatus(status, details, (app) => toggle(applicationGroup(app), true));
  const [showApproval, setShowApproval] = useState(false);
  // The checklist item whose details panel is open, in the gather-documents step.
  const [selectedDoc, setSelectedDoc] = useState<string | null>(null);
  const { flow, activeApp, apps, loading, start, currentStep, stepIndex } = f;
  const openedFromLink = useRef(false);
  const pendingStart = useRef(false);
  useEffect(() => {
    if (!caseId || loading || openedFromLink.current) return;
    openedFromLink.current = true;
    const url = new URL(window.location.href);
    const program = url.searchParams.get("program");
    if (!program || !apps.some((app) => app.program === program)) return;
    const rawStep = url.searchParams.get("step");
    const initialStep = rawStep && rawStep in STEP_LABELS ? (rawStep as ApplicationStep) : null;
    const rawScreen = Number(url.searchParams.get("q"));
    const initialScreen = Number.isInteger(rawScreen) && rawScreen > 0 ? rawScreen - 1 : 0;
    pendingStart.current = true;
    start(program, initialStep, initialScreen);
  }, [caseId, loading, apps, start]);

  // Keep the active application and step in the URL so reloading returns to the same screen.
  useEffect(() => {
    if (!openedFromLink.current || flow.step === "loading") return;
    if (pendingStart.current) {
      if (flow.step === "list") return;
      pendingStart.current = false;
    }
    const url = new URL(window.location.href);
    const before = url.toString();
    if (flow.step === "list") {
      url.searchParams.delete("program");
      url.searchParams.delete("step");
      url.searchParams.delete("q");
    } else {
      url.searchParams.set("program", flow.program);
      if (currentStep) url.searchParams.set("step", currentStep);
      else url.searchParams.delete("step");
      if (currentStep === "update_information" && stepIndex > 0) url.searchParams.set("q", String(stepIndex + 1));
      else url.searchParams.delete("q");
    }
    if (url.toString() !== before) {
      window.history.replaceState(null, "", url);
    }
  }, [flow, currentStep, stepIndex]);

  const error = f.failure && <p role="alert" className="text-destructive">{f.failure}</p>;

  if (flow.step === "loading") {
    return <p role="status" className="py-8">Preparing your {programDisplayName(flow.program)} application…</p>;
  }

  if (flow.step === "status" && activeApp && showApproval && !activeApp.renewal_record_id) {
    return (
      <ApprovalForm program={activeApp.program} busy={f.busy} error={f.failure}
        onSave={(details) => updateStatus("accepted", details)} onCancel={() => setShowApproval(false)} />
    );
  }

  if (flow.step === "status" && activeApp) {
    const status = activeApp.status;
    return (
      <StepLayout flow={f} program={flow.program} step="update_status">
        {error}
        <Card>
          <CardContent className="space-y-4">
            <p>Current status <strong className="ml-2">{APP_STATUS_LABELS[status]}</strong></p>
            <div className="flex flex-wrap gap-2">
              {status === "accepted" && (activeApp.renewal_record_id
                ? <Link className={buttonVariants({ variant: "outline" })} href="/dashboard/records#renewals">View records</Link>
                : <Button disabled={f.busy} onClick={() => setShowApproval(true)}>Add to Records &amp; Renewal</Button>)}
              {status === "archived" ? (
                <Button disabled={f.busy} onClick={() => updateStatus("restore")}>Restore application</Button>
              ) : (
                <>
                  {status === "pending_determination" && (
                    <>
                      <Button disabled={f.busy} onClick={() => setShowApproval(true)}>Mark approved</Button>
                      <Button variant="outline" disabled={f.busy} onClick={() => updateStatus("denied")}>Mark denied</Button>
                      <Button variant="outline" disabled={f.busy} onClick={() => updateStatus("in_progress")}>Move back to in progress</Button>
                    </>
                  )}
                  {status !== "pending_determination" && status !== "accepted" && status !== "denied" && (
                    <Button disabled={f.busy} onClick={() => updateStatus("pending_determination")}>Mark pending determination</Button>
                  )}
                  {status !== "accepted" && status !== "denied" && <Button variant="outline" disabled={f.busy} onClick={() => updateStatus("archived")}>Archive application</Button>}
                </>
              )}
            </div>
          </CardContent>
        </Card>
      </StepLayout>
    );
  }

  if (flow.step !== "list" && activeApp) {
    const stage = flow.step === "questions" ? "update_information"
      : flow.step === "documents" ? "gather_documents"
      : flow.step === "preview" ? "review_forms" : "follow_up";
    const checklist = flow.step === "documents" ? activeApp.required_documents : activeApp.next_steps;
    const items = [...new Set(checklist)];
    const submissionGuide = flow.step === "documents" ? SUBMISSION_DOCUMENT_GUIDANCE[activeApp.program] : undefined;
    // Optional documents that can autofill answers, excluding any already covered as mandatory.
    const optionalGuides = flow.step === "documents" ? optionalAutofillDocuments(activeApp.program, items) : [];
    const optionalItems: ChecklistItem[] = optionalGuides.map((guide) => ({ key: guide.title, label: guide.title }));
    const flaggedKeys = new Set(f.flaggedDocuments);
    const completedUploads = new Set(
      Object.entries(f.uploads)
        .filter(([key, upload]) => !upload.reading && !upload.readError && (!needsReview(upload) || f.checked.includes(key)))
        .map(([key]) => key),
    );
    for (const item of f.savedWithoutFile) completedUploads.add(item);
    // The title and guide for the item whose side panel is open.
    const optionalByTitle = new Map(optionalGuides.map((guide) => [guide.title, guide]));
    const baseGuide: DocumentGuide | undefined = selectedDoc
      ? optionalByTitle.get(selectedDoc) ?? guideFor(selectedDoc, activeApp.program)
      : undefined;
    const immigrationNote = baseGuide?.id === "citizenship"
      ? immigrationStatusBlurb(f.recipientCitizenshipStatus, f.recipientName)
      : undefined;
    const selectedGuide: DocumentGuide | undefined = baseGuide && immigrationNote
      ? { ...baseGuide, note: immigrationNote }
      : baseGuide;

    return (
      <StepLayout flow={f} program={flow.program} step={stage} suspendArrows={Boolean(selectedDoc)}>
        {error}
        {flow.step === "questions" && f.screens.length > 0 && (
          <Card className="py-4">
            <CardContent className="divide-y [&_[data-slot=label]]:font-normal [&_.font-medium]:font-normal">
              <QuestionScreen screen={f.currentScreen} answers={f.answers} errors={f.errors} onAnswer={f.answer} />
            </CardContent>
          </Card>
        )}
        {(flow.step === "documents" || flow.step === "follow_up") && (
          <>
            {flow.step === "documents" ? (
              <>
                <div className="space-y-2.5">
                  <p className="text-sm text-muted-foreground">
                    {f.accountUploads
                      ? "Files are encrypted and saved to your account for 90 days. You can delete them sooner."
                      : "Account uploads are unavailable on this server. Your existing browser files remain on this device."}
                  </p>
                  {f.accountUploads && f.legacyCount > 0 && (
                    <div className="space-y-2 rounded-lg border p-4">
                      <p>Found {f.legacyCount} {f.legacyCount === 1 ? "document" : "documents"} saved only in this browser.
                        Moving them to your account removes the local copies after each successful upload.</p>
                      <Button variant="outline" disabled={f.busy || f.readingDocuments} onClick={f.importLegacyUploads}>
                        Move documents to my account
                      </Button>
                    </div>
                  )}
                  <h3 className="text-xl">Mandatory documents</h3>
                  {f.showMissing && (
                    <p ref={scrollToMessage} role="alert" className="text-sm text-destructive">Upload or retry each mandatory document to continue.</p>
                  )}
                  {f.showFlagged && (
                    <p ref={scrollToMessage} role="alert" className="text-sm text-destructive">
                      Some documents need review. Replace or delete them, or check them off if they&rsquo;re correct.
                    </p>
                  )}
                  {submissionGuide && (
                    <section className="space-y-2 rounded-lg border p-4">
                      <h3 className="font-sans text-base font-semibold">{submissionGuide.title}</h3>
                      <p className="text-sm text-muted-foreground">{submissionGuide.instructions}</p>
                      <a href={submissionGuide.source} target="_blank" rel="noopener noreferrer"
                        className="inline-block text-sm text-primary underline underline-offset-2">Official instructions</a>
                    </section>
                  )}
                  {items.length ? (
                    <DocumentChecklist
                      items={items.map((item) => ({ key: item, label: item }))}
                      checked={f.checked} completed={completedUploads} flagged={flaggedKeys} disabled={f.busy}
                      onToggle={f.toggleDocumentChecked}
                      onOpen={setSelectedDoc}
                    />
                  ) : (
                    !submissionGuide && <p className="text-muted-foreground">There are no supporting documents on your checklist.</p>
                  )}
                </div>
                {optionalItems.length > 0 && (
                  <div className="space-y-2.5">
                    <h3 className="text-xl">Optional documents for autofill</h3>
                    <DocumentChecklist
                      items={optionalItems}
                      checked={f.checked} completed={completedUploads} flagged={flaggedKeys} disabled={f.busy}
                      onToggle={f.toggleDocumentChecked}
                      onOpen={setSelectedDoc}
                    />
                  </div>
                )}
              </>
            ) : (
              <>
                {items.length ? (
                  <ul className="divide-y rounded-lg border bg-card">
                    {items.map((item) => (
                      <li key={item}>
                        <label className="flex cursor-pointer items-start gap-3 p-4">
                          <input
                            type="checkbox"
                            className="mt-1 size-4 shrink-0 accent-primary"
                            checked={f.checked.includes(item)}
                            disabled={f.busy}
                            onChange={(event) => {
                              const selected = event.target.checked;
                              f.setChecked((prev) => selected ? [...prev, item] : prev.filter((value) => value !== item));
                            }}
                          />
                          {item}
                        </label>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted-foreground">There are no follow-up steps on your checklist.</p>
                )}
              </>
            )}
          </>
        )}
        {flow.step === "preview" && (
          <>
            <div className="flex justify-end">
              <Button variant="outline" onClick={f.download}>
                <Download aria-hidden="true" /> Download forms
              </Button>
            </div>
            <iframe src={`${flow.pdfUrl}#navpanes=0`} className="h-[75vh] w-full rounded-lg border" title="Filled application forms" />
          </>
        )}
        {flow.step === "documents" && selectedDoc && (
          <DocumentSidebar
            title={selectedDoc}
            guide={selectedGuide}
            savedWithoutFile={f.savedWithoutFile.has(selectedDoc)}
            upload={f.uploads[selectedDoc]}
            confirmed={f.checked.includes(selectedDoc)}
            busy={f.busy || f.readingDocuments || !f.accountUploads}
            onUpload={(file) => f.uploadFor(selectedDoc, file)}
            onDelete={() => f.deleteUpload(selectedDoc)}
            onRetry={() => f.retryUpload(selectedDoc)}
            onConfirmChange={(selected) => f.toggleDocumentChecked(selectedDoc, selected)}
            onClose={() => setSelectedDoc(null)}
          />
        )}
      </StepLayout>
    );
  }

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="page-title">Program Applications</h1>
        <p className="text-muted-foreground">Caregiver assistance programs you may be eligible for, ranked by match strength</p>
      </header>
      {error}
      {f.loading ? (
        <p role="status">Loading applications…</p>
      ) : (
        !f.apps.length && !f.failure && <p className="text-muted-foreground">
          {caseId ? "There are no new program applications to show." : "Complete intake and eligibility to see program applications."}
        </p>
      )}
      {f.apps.length > 0 && (Object.keys(APPLICATION_GROUPS) as ApplicationGroup[]).map((group) => {
        const apps = f.apps.filter((app) => applicationGroup(app) === group);
        const open = expanded.has(group);
        return (
          <section key={group} className="space-y-4">
            <h2>
              <button type="button" aria-expanded={open} aria-controls={`applications-${group}`} onClick={() => toggle(group, !open)}
                className="flex w-full items-center gap-2.5 border-b pb-2.5 text-left text-2xl sm:text-3xl text-primary">
                <ChevronDown aria-hidden="true" className={`size-6 transition-transform ${open ? "" : "-rotate-90"}`} />
                {APPLICATION_GROUPS[group]}
                <span className="text-lg text-muted-foreground">({apps.length})</span>
              </button>
            </h2>
            {open && (
              <div id={`applications-${group}`}>
                {apps.length
                  ? <ApplicationList apps={apps} caseId={caseId} />
                  : <p className="text-muted-foreground">{EMPTY_GROUP_MESSAGES[group]}</p>}
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}
