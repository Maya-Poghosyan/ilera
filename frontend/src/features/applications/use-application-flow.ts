"use client";

import { useEffect, useRef, useState } from "react";
import { completeApplication, listApplications, previewApplication, readApplicationDocument, saveApplicationProgress, startApplication, updateAppStatus } from "@/features/applications/api";
import { visibleScreens } from "@/features/applications/screens";
import type { AppQuestion, ApplicationEntry, ApplicationStep, ApprovalDetails, AppStatus } from "@/features/applications/types";
import { applicationSteps } from "@/features/applications/types";
import { type Answers, type AnswerValue, type Question, validateQuestions } from "@/features/intake/schema";
import { needsReview, type DocumentUpload } from "@/features/applications/components/document-sidebar";
import { deleteApplicationUpload, listApplicationUploads, saveApplicationUpload, updateApplicationUpload, legacyUploads, removeLegacyUpload, previewPath, type StoredApplicationUpload } from "@/features/applications/upload-storage";

type Flow =
  | { step: "list" }
  | { step: "loading" | "documents" | "follow_up" | "status"; program: string }
  | { step: "questions"; program: string; questions: AppQuestion[] }
  | { step: "preview"; program: string; pdfUrl: string };

type Progress = Parameters<typeof saveApplicationProgress>[2];

/** A document read to fill in answers. Kept in memory only. */
export type AppDocument = { id: string; name: string } & (
  | { status: "reading" }
  | { status: "read"; filled: number; kept: number }
  | { status: "failed"; message: string }
);

const PROFILE_SOURCE = "your profile";
const isBlank = (value: AnswerValue | undefined) => value === undefined || value === null || value === "" || (Array.isArray(value) && value.length === 0);

const FLOW_STEPS: Record<Exclude<Flow["step"], "list" | "loading">, ApplicationStep> = {
  questions: "update_information",
  documents: "gather_documents",
  preview: "review_forms",
  follow_up: "follow_up",
  status: "update_status",
};

export function useApplicationFlow(caseId: string | null) {
  const [apps, setApps] = useState<ApplicationEntry[]>([]);
  const [recipientName, setRecipientName] = useState<string | null>(null);
  const [recipientCitizenshipStatus, setRecipientCitizenshipStatus] = useState<string | null>(null);
  const [loadedCase, setLoadedCase] = useState<string | null>(null);
  const [flow, setFlow] = useState<Flow>({ step: "list" });
  const [failure, setFailure] = useState("");
  const [answers, setAnswers] = useState<Answers>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [stepIndex, setStepIndex] = useState(0);
  const [documentChecks, setDocumentChecks] = useState<string[]>([]);
  const [checked, setChecked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  // Where a prefilled answer came from, until the caregiver changes it.
  const [filledFrom, setFilledFrom] = useState<Record<string, string>>({});
  const [documents, setDocuments] = useState<AppDocument[]>([]);
  // The last file uploaded for each checklist item, kept in memory for its preview.
  const [uploads, setUploads] = useState<Record<string, DocumentUpload>>({});
  // Set when the caregiver tries to continue with a document missing or still flagged.
  const [triedToContinue, setTriedToContinue] = useState(false);
  const [questions, setQuestions] = useState<AppQuestion[]>([]);
  const storedUploads = useRef(new Map<string, StoredApplicationUpload>());
  const [legacy, setLegacy] = useState<Awaited<ReturnType<typeof legacyUploads>>>([]);
  const [accountUploads, setAccountUploads] = useState(false);
  const uploadSession = useRef(0);
  const loadedProgramRef = useRef<string | null>(null);
  const pending = useRef(false);
  const answersRef = useRef(answers);
  useEffect(() => { answersRef.current = answers; }, [answers]);

  useEffect(() => {
    if (!caseId) return;
    let active = true;
    listApplications(caseId)
      .then((data) => {
        if (!active) return;
        setApps(data.applications);
        setAccountUploads(Boolean(data.account_uploads));
        setRecipientName(data.recipient_name ?? null);
        setRecipientCitizenshipStatus(data.recipient_citizenship_status ?? null);
      })
      .catch(() => { if (active) setFailure("Could not load applications. Refresh to try again."); })
      .finally(() => { if (active) setLoadedCase(caseId); });
    return () => { active = false; };
  }, [caseId]);

  const activeApp = flow.step === "list" ? undefined : apps.find((app) => app.program === flow.program);
  const pdfUrl = flow.step === "preview" ? flow.pdfUrl : null;
  useEffect(() => () => { if (pdfUrl) URL.revokeObjectURL(pdfUrl); }, [pdfUrl]);

  const screens = flow.step === "questions" ? visibleScreens(flow.questions, answers) : [];
  const currentScreen = screens[stepIndex] ?? [];

  async function run(action: () => Promise<void>, message: string) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setFailure("");
    try {
      await action();
    } catch {
      setFailure(message);
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  async function save(program: string, progress: Progress) {
    if (!caseId) return;
    const saved = await saveApplicationProgress(caseId, program, progress);
    setApps((prev) => prev.map((app) => app.program === program ? {
      ...app,
      ...saved,
      ready_documents: progress.ready_documents ?? app.ready_documents,
      completed_follow_ups: progress.completed_follow_ups ?? app.completed_follow_ups,
    } : app));
  }

  async function showPreview(program: string) {
    if (!caseId) return;
    const blob = await previewApplication(caseId, program, {});
    setFlow({ step: "preview", program, pdfUrl: URL.createObjectURL(blob) });
  }

  /** Loads the form questions, with any saved answers and account uploads restored. */
  async function loadQuestions(
    app: ApplicationEntry,
    destination: "documents" | "questions",
    initialScreen = 0,
    session = uploadSession.current,
    { showLoading = true }: { showLoading?: boolean } = {},
  ) {
    if (!caseId) return;
    const { program } = app;
    if (showLoading) setFlow({ step: "loading", program });
    try {
      const [result, storedList, local] = await Promise.all([
        startApplication(caseId, program),
        accountUploads ? listApplicationUploads(caseId, program) : [],
        legacyUploads(caseId, program).catch(() => []),
      ]);
      if (result.error) throw new Error(result.error);
      if (uploadSession.current !== session) return;

      const known = result.profile_answers ?? {};
      const mergedAnswers: Answers = { ...known, ...result.answers };
      const restoredFilledFrom: Record<string, string> = Object.fromEntries(
        Object.keys(known).map((id) => [id, PROFILE_SOURCE]),
      );
      const restoredUploads: Record<string, DocumentUpload> = {};
      const resumeItems: Array<{ item: string; file: Blob; previewUrl: string; name: string }> = [];

      // Show browser-only files until the owner chooses to migrate. A newer account
      // copy always wins if both stores contain the same checklist item.
      const accountItems = new Set(storedList.map(record => record.item));
      const browserOnly = local.filter(record => !accountItems.has(record.item));
      const available = [...storedList, ...browserOnly];
      for (const stored of available) {
        const previewUrl = "id" in stored && !stored.file
          ? previewPath(stored)
          : URL.createObjectURL(stored.file!);
        restoredUploads[stored.item] = {
          id: "id" in stored ? stored.id : undefined,
          browserOnly: !accountItems.has(stored.item),
          name: stored.name,
          file: stored.file,
          previewUrl,
          type: stored.type,
          reading: stored.reading,
          acceptedFlash: false,
          filled: stored.filled ?? {},
          nameMismatch: stored.nameMismatch ?? null,
          cardValidation: stored.cardValidation ?? null,
          readError: stored.readError ?? null,
        };
        for (const [field, value] of Object.entries(stored.filled ?? {})) {
          if (isBlank(mergedAnswers[field])) {
            mergedAnswers[field] = value;
            restoredFilledFrom[field] = `${stored.name}, page ${stored.pages?.[field] ?? 1}`;
          }
        }
        if (stored.reading && stored.file) {
          resumeItems.push({ item: stored.item, file: stored.file, previewUrl, name: stored.name });
        }
      }

      // Skip questions already known from intake/profile, uploaded documents, or prior applications so Step 2 only asks what's new.
      const remainingQuestions = result.questions.map(q => ({ ...q, prefilled: q.field_id in restoredFilledFrom }));

      clearUploads();
      storedUploads.current = new Map(storedList.map(record => [record.item, record]));
      setLegacy(browserOnly);
      setUploads(restoredUploads);
      setAnswers(mergedAnswers);
      setFilledFrom(restoredFilledFrom);
      setQuestions(remainingQuestions);
      loadedProgramRef.current = program;
      setErrors({});
      setDocumentChecks(storedList.filter(record =>
        !record.reading && !record.readError && (record.confirmed || !needsReview(record))
      ).map(record => record.item));
      for (const pendingItem of resumeItems) {
        readDocument(program, pendingItem.file, session, {
          item: pendingItem.item,
          previewUrl: pendingItem.previewUrl,
          name: pendingItem.name,
        });
      }
      if (destination === "documents") {
        setStepIndex(0);
        setFlow({ step: "documents", program });
      } else {
        const count = visibleScreens(remainingQuestions, mergedAnswers).length;
        if (count === 0) {
          if (showLoading) await showPreview(program);
          else {
            setStepIndex(0);
            setFlow({ step: "documents", program });
          }
        } else {
          setStepIndex(Math.min(Math.max(initialScreen, 0), count - 1));
          setFlow({ step: "questions", program, questions: remainingQuestions });
        }
      }
    } catch (error) {
      if (showLoading) setFlow({ step: "list" });
      throw error;
    }
  }

  function start(program: string, initialStep?: ApplicationStep | null, initialScreen = 0) {
    const app = apps.find((item) => item.program === program);
    if (!caseId || !app) return;
    uploadSession.current += 1;
    loadedProgramRef.current = null;
    const session = uploadSession.current;
    setDocuments([]);
    clearUploads();
    setQuestions([]);
    setAnswers({});
    setErrors({});
    setStepIndex(0);
    const requestedStep = initialStep && applicationSteps(app.has_forms).includes(initialStep) ? initialStep : null;
    void run(async () => {
      if (requestedStep === "update_status") {
        setFlow({ step: "status", program });
      } else if (requestedStep === "follow_up") {
        setChecked(app.completed_follow_ups);
        setFlow({ step: "follow_up", program });
      } else if (requestedStep === "review_forms") {
        await showPreview(program);
      } else if (requestedStep === "gather_documents") {
        await loadQuestions(app, "documents", 0, session);
      } else if (requestedStep === "update_information") {
        await loadQuestions(app, "questions", initialScreen, session);
      } else if (["pending_determination", "accepted", "denied", "archived"].includes(app.status)) {
        setFlow({ step: "status", program });
      } else if (!app.has_forms || app.stage === "follow_up" || app.status === "completed") {
        setChecked(app.completed_follow_ups);
        setFlow({ step: "follow_up", program });
      } else if (app.stage === "review_forms") {
        await showPreview(program);
      } else {
        await loadQuestions(app, app.stage === "gather_documents" ? "documents" : "questions", 0, session);
      }
    }, `Could not open the ${program} application. Please try again.`);
  }

  function answer(fieldId: string, value: AnswerValue) {
    setAnswers((prev) => ({ ...prev, [fieldId]: value }));
    setFilledFrom((prev) => {
      if (!(fieldId in prev)) return prev;
      const next = { ...prev };
      delete next[fieldId];
      return next;
    });
    setErrors((prev) => {
      if (!prev[fieldId]) return prev;
      const next = { ...prev };
      delete next[fieldId];
      return next;
    });
  }

  /** Answers on the screens currently shown, ready to save. */
  function visibleAnswers() {
    return Object.fromEntries(screens.flat(2).filter((question) => question.field_id in answers)
      .map((question) => [question.field_id, answers[question.field_id]]));
  }

  function next() {
    if (flow.step !== "questions") return;
    if (stepIndex >= screens.length - 1) return finishQuestions();
    // Save partial answers between pages. Only finishQuestions validates the whole stage.
    const { program } = flow;
    void run(async () => {
      await save(program, { stage: "update_information", answers: visibleAnswers() });
      setErrors({});
      setStepIndex((index) => index + 1);
    }, "Could not save your answers. Please try again.");
  }

  const tick = (item: string) => setDocumentChecks((prev) => prev.includes(item) ? prev : [...prev, item]);
  const untick = (item: string) => setDocumentChecks((prev) => prev.filter((value) => value !== item));

  /** Reads one file and fills the blank answers it gives; answers already given are kept. */
  function readDocument(
    program: string,
    file: Blob,
    session: number,
    target?: { item: string; previewUrl: string; name?: string },
  ) {
    if (!caseId) return;
    const docName = target?.name ?? (file instanceof File ? file.name : "document");
    const id = crypto.randomUUID();
    setDocuments((prev) => [...prev, { id, name: docName, status: "reading" }]);
    const record = target ? storedUploads.current.get(target.item) : undefined;
    void readApplicationDocument(caseId, program, file, target?.item).then(async (result) => {
      if (uploadSession.current !== session) return;
      if (record && storedUploads.current.get(record.item)?.id !== record.id) {
        setDocuments(prev => prev.filter(d => d.id !== id));
        return;
      }
      if (record) {
        const filled = { ...record.filled };
        if (result.ok) {
          for (const [field, value] of Object.entries(result.answers)) {
            if (isBlank(answersRef.current[field])) filled[field] = value;
          }
        }
        const updated = {
          ...record, reading: false, filled,
          pages: result.ok ? result.pages : record.pages,
          nameMismatch: result.ok ? result.nameMismatch ?? null : null,
          cardValidation: result.ok ? result.cardValidation ?? null : null,
          readError: result.ok ? null : result.message,
          confirmed: result.ok && !needsReview(result),
        };
        try {
          await updateApplicationUpload(updated);
          if (uploadSession.current !== session) return;
          if (storedUploads.current.get(record.item)?.id !== record.id) {
            setDocuments(prev => prev.filter(d => d.id !== id));
            return;
          }
          storedUploads.current.set(record.item, updated);
        } catch {
          if (uploadSession.current !== session) return;
          const message = "Could not save the document check. Please retry.";
          setFailure(message);
          result = { ok: false, message };
        }
      }
      if (uploadSession.current !== session) return;
      if (!result.ok) {
        setDocuments((prev) => prev.map((d) => d.id === id ? { id, name: d.name, status: "failed", message: result.message } : d));
        if (target) {
          setUploads((prev) => {
            const existing = prev[target.item];
            if (!existing || existing.previewUrl !== target.previewUrl) return prev;
            const nextUpload: DocumentUpload = { ...existing, reading: false, readError: result.message };
            return { ...prev, [target.item]: nextUpload };
          });
          untick(target.item);
        }
        return;
      }
      const current = answersRef.current;
      const entries = Object.entries(result.answers);
      const blank = entries.filter(([field]) => isBlank(current[field]));
      const kept = entries.filter(([field, value]) => !isBlank(current[field]) && JSON.stringify(current[field]) !== JSON.stringify(value)).length;
      const blankAnswers = Object.fromEntries(blank);
      setAnswers((prev) => ({ ...prev, ...Object.fromEntries(blank.filter(([field]) => isBlank(prev[field]))) }));
      setFilledFrom((prev) => ({ ...prev, ...Object.fromEntries(blank.map(([field]) => [field, `${docName}, page ${result.pages[field] ?? 1}`])) }));
      const newlyFilled = new Set(blank.map(([field]) => field));
      if (newlyFilled.size > 0) {
        setQuestions((prev) => prev.map((q) => newlyFilled.has(q.field_id) ? { ...q, prefilled: true } : q));
      }
      setErrors((prev) => Object.fromEntries(Object.entries(prev).filter(([field]) => !blank.some(([f]) => f === field))));
      if (target) {
        const accepted = !needsReview(result);
        setUploads((prev) => {
          const existing = prev[target.item];
          if (!existing || existing.previewUrl !== target.previewUrl) return prev;
          const nextFilled = { ...existing.filled, ...blankAnswers };
          const nextNameMismatch = result.nameMismatch ?? null;
          const nextCardValidation = result.cardValidation ?? null;
          return {
            ...prev,
            [target.item]: {
              ...existing,
              reading: false,
              acceptedFlash: accepted,
              filled: nextFilled,
              nameMismatch: nextNameMismatch,
              cardValidation: nextCardValidation,
            },
          };
        });
        if (accepted) {
          window.setTimeout(() => {
            if (uploadSession.current !== session) return;
            setUploads((prev) => {
              const existing = prev[target.item];
              if (!existing || existing.previewUrl !== target.previewUrl || !existing.acceptedFlash) return prev;
              return { ...prev, [target.item]: { ...existing, acceptedFlash: false } };
            });
          }, 2200);
        }
        // A flagged document stays unticked until the caregiver reviews it and ticks it.
        if (!record || !accepted) untick(target.item);
        else tick(target.item);
      }
      setDocuments((prev) => prev.map((d) => d.id === id ? { id, name: d.name, status: "read", filled: blank.length, kept } : d));
    });
  }

  /** Reads documents and fills the blank answers they give; answers already given are kept. */
  function addDocuments(files: File[]) {
    if (!caseId || flow.step !== "documents") return;
    const { program } = flow;
    const session = uploadSession.current;
    for (const file of files) readDocument(program, file, session);
  }

  function uploadFor(item: string, file: File) {
    if (!caseId || !accountUploads || flow.step !== "documents" || uploads[item]?.reading) return;
    const { program } = flow;
    const session = uploadSession.current;
    void run(async () => {
      const stored = await saveApplicationUpload({
        caseId, program, item, file, name: file.name, type: file.type,
        reading: true, filled: uploads[item]?.filled ?? {},
        nameMismatch: null, cardValidation: null, readError: null, confirmed: false,
      }, storedUploads.current.get(item)?.id);
      if (session !== uploadSession.current) return;
      storedUploads.current.set(item, stored);
      if (uploads[item]?.browserOnly) {
        await removeLegacyUpload(caseId, program, item).catch(() => setFailure("Saved to your account, but the old browser copy could not be removed."));
        setLegacy(prev => prev.filter(record => record.item !== item));
      }
      const previewUrl = URL.createObjectURL(file);
      if (uploads[item]) URL.revokeObjectURL(uploads[item].previewUrl);
      setUploads(prev => ({ ...prev, [item]: { ...stored, previewUrl } }));
      untick(item);
      readDocument(program, file, session, { item, previewUrl, name: file.name });
    }, "Could not save this document. Check the file or reopen the application and try again.");
  }

  function importLegacyUploads() {
    if (!caseId || !accountUploads || flow.step !== "documents") return;
    const { program } = flow;
    void run(async () => {
      for (const record of legacy) {
        if (storedUploads.current.has(record.item)) continue;
        const stored = await saveApplicationUpload(record);
        storedUploads.current.set(record.item, stored);
        await removeLegacyUpload(caseId, program, record.item);
      }
      if (activeApp) await loadQuestions(activeApp, "documents");
    }, "Some documents could not be moved. Reopen the application to check your saved files.");
  }

  /** Re-runs the precheck for an upload whose check failed (e.g. offline/connection drop). */
  function retryUpload(item: string) {
    if (!caseId || flow.step !== "documents") return;
    const existing = uploads[item];
    if (!existing?.file) return;
    const { program } = flow;
    const file = existing.file;
    setUploads((prev) => ({
      ...prev,
      [item]: { ...existing, reading: true, readError: null, acceptedFlash: false },
    }));
    untick(item);
    readDocument(program, file, uploadSession.current, { item, previewUrl: existing.previewUrl, name: existing.name });
  }

  function toggleDocumentChecked(item: string, selected: boolean) {
    const record = storedUploads.current.get(item);
    const toggle = () => selected ? tick(item) : untick(item);
    if (!record || uploads[item]?.readError || !needsReview(uploads[item])) return;
    if (uploads[item]?.reading) return;
    void run(async () => {
      const updated = { ...record, confirmed: selected };
      await updateApplicationUpload(updated);
      storedUploads.current.set(item, updated);
      toggle();
    }, "Could not save your document confirmation. Please try again.");
  }

  /**
   * Deletes an item's upload, unticks it, and clears the answers it filled in.
   * Answers the caregiver has changed since are kept.
   */
  function deleteUpload(item: string) {
    const upload = uploads[item];
    if (!upload || !activeApp) return;
    const { program, stage } = activeApp;
    const cleared: Answers = Object.fromEntries(Object.entries(upload.filled)
      .filter(([field, value]) => JSON.stringify(answers[field]) === JSON.stringify(value))
      .map(([field]) => [field, null]));
    void run(async () => {
      // Past this step the answers may already be saved, so they are cleared there too.
      const clearAnswers = stage !== "gather_documents" && Object.keys(cleared).length > 0;
      if (clearAnswers || activeApp.ready_documents.includes(item)) {
        await save(program, {
          stage,
          answers: clearAnswers ? cleared : undefined,
          ready_documents: activeApp.ready_documents.filter((key) => key !== item),
        });
      }
      const record = storedUploads.current.get(item);
      if (record) await deleteApplicationUpload(record);
      else if (caseId && upload.browserOnly) {
        await removeLegacyUpload(caseId, program, item);
        setLegacy(prev => prev.filter(record => record.item !== item));
      }
      storedUploads.current.delete(item);
      URL.revokeObjectURL(upload.previewUrl);
      setUploads((prev) => Object.fromEntries(Object.entries(prev).filter(([key]) => key !== item)));
      setAnswers((prev) => ({ ...prev, ...cleared }));
      setFilledFrom((prev) => Object.fromEntries(Object.entries(prev).filter(([field]) => !(field in cleared))));
      if (Object.keys(cleared).length > 0) {
        setQuestions((prev) => prev.map((q) => q.field_id in cleared ? { ...q, prefilled: false } : q));
      }
      untick(item);
      setTriedToContinue(false);
    }, "Could not delete this document. Please try again.");
  }

  /** Frees every kept preview and forgets the uploads. */
  function clearUploads() {
    storedUploads.current.clear();
    setLegacy([]);
    setTriedToContinue(false);
    setUploads((prev) => {
      for (const upload of Object.values(prev)) URL.revokeObjectURL(upload.previewUrl);
      return {};
    });
  }

  /** Saves the answers and moves to form review, or shows the first screen with a missing answer. */
  function finishQuestions() {
    if (flow.step !== "questions") return;
    for (const [index, screen] of screens.entries()) {
      const invalid = validateQuestions(screen.flat() as Question[], answers);
      if (Object.keys(invalid).length) {
        setStepIndex(index);
        return setErrors(invalid);
      }
    }
    const { program } = flow;
    const toSave = visibleAnswers();
    void run(async () => {
      await save(program, { stage: "review_forms", answers: toSave });
      await showPreview(program);
    }, "Could not save your answers. Please try again.");
  }

  const readingDocuments = documents.some((document) => document.status === "reading");

  function continueFromDocuments() {
    if (!activeApp || readingDocuments) return;
    if (!stepComplete) return setTriedToContinue(true);
    const { program } = activeApp;
    void run(async () => {
      const hasQuestions = visibleScreens(questions, answers).length > 0;
      await save(program, { stage: hasQuestions ? "update_information" : "review_forms", ready_documents: [...completedUploads] });
      if (hasQuestions) {
        setStepIndex(0);
        setErrors({});
        setFlow({ step: "questions", program, questions });
      } else {
        await showPreview(program);
      }
    }, "Could not save your document progress. Please try again.");
  }

  function download() {
    if (flow.step !== "preview") return;
    const link = document.createElement("a");
    link.href = flow.pdfUrl;
    link.download = `${flow.program.toLowerCase().replace(/\s+/g, "_")}.pdf`;
    link.click();
  }

  function followUp() {
    if (!activeApp) return;
    const { program, completed_follow_ups } = activeApp;
    void run(async () => {
      await save(program, { stage: "follow_up" });
      setChecked(completed_follow_ups);
      setFlow({ step: "follow_up", program });
    }, "Could not save your progress. Please try again.");
  }

  function saveFollowUps(complete = false) {
    if (!caseId || !activeApp) return;
    const { program } = activeApp;
    void run(async () => {
      await save(program, { stage: "follow_up", completed_follow_ups: checked });
      if (complete) {
        const saved = await completeApplication(caseId, program);
        setApps((prev) => prev.map((app) => app.program === program ? { ...app, status: saved.status } : app));
      }
      setFlow({ step: "list" });
    }, "Could not save your follow-up steps. Please try again.");
  }

  function updateStatus(status: AppStatus | "restore", approval?: ApprovalDetails, onSaved?: (app: ApplicationEntry) => void) {
    if (!caseId || !activeApp) return;
    const { program } = activeApp;
    void run(async () => {
      const saved = await updateAppStatus(caseId, program, status, approval);
      const updated: ApplicationEntry = {
        ...activeApp, ...saved,
        determination: saved.status === "accepted" ? "approved" : saved.status === "denied" ? "denied" : activeApp.determination,
      };
      setApps((prev) => prev.map((app) => app.program === program ? updated : app));
      onSaved?.(updated);
      setFlow({ step: "list" });
    }, "Could not update the application status. Please try again.");
  }

  const steps = applicationSteps(!!activeApp?.has_forms);
  const step = flow.step === "list" || flow.step === "loading" ? null : FLOW_STEPS[flow.step];
  const stepAt = step ? steps.indexOf(step) : -1;
  const previousStep = stepAt > 0 ? steps[stepAt - 1] : null;
  const nextStep = stepAt >= 0 && stepAt < steps.length - 1 ? steps[stepAt + 1] : null;

  // Historical checklist ticks and browser previews are not storage receipts.
  const completedUploads = new Set(documentChecks.filter(item => {
    const upload = uploads[item];
    return upload?.id && !upload.reading && !upload.readError;
  }));
  const documentsMissing = (activeApp?.required_documents ?? []).some(item =>
    !uploads[item]?.id || uploads[item].reading || uploads[item].readError
  );
  const flaggedDocuments = Object.keys(uploads).filter(item =>
    uploads[item].id && needsReview(uploads[item]) && !completedUploads.has(item)
  );
  /**
   * Whether the current step is finished, which is what lets the application move forward.
   * Documents: every mandatory document has a file uploaded and no flag is left to review. Questions: every visible screen's
   * required answers are given. Follow-up: every step is ticked. Review has nothing to finish.
   */
  const stepComplete = (() => {
    if (flow.step === "documents") return !documentsMissing && !flaggedDocuments.length;
    if (flow.step === "questions") return screens.every((screen) => Object.keys(validateQuestions(screen.flat() as Question[], answers)).length === 0);
    if (flow.step === "follow_up") return activeApp ? [...new Set(activeApp.next_steps)].every((item) => checked.includes(item)) : true;
    return true;
  })();

  /** Moving forward steps across question pages and sections, saving each step along the way. */
  function goToNextStep() {
    if (flow.step === "documents") return continueFromDocuments();
    if (flow.step === "questions") return next();
    if (!activeApp || !stepComplete) return;
    if (flow.step === "preview") return followUp();
    if (flow.step === "follow_up") {
      const { program, stage, completed_follow_ups } = activeApp;
      void run(async () => {
        if (checked.join() !== completed_follow_ups.join()) await save(program, { stage, completed_follow_ups: checked });
        setFlow({ step: "status", program });
      }, "Could not save your follow-up steps. Please try again.");
    }
  }

  function goToPreviousStep() {
    if (flow.step === "questions" && stepIndex > 0) {
      setErrors({});
      setStepIndex((index) => index - 1);
      return;
    }
    if (!activeApp || !previousStep) return;
    const { program, stage } = activeApp;
    void run(async () => {
      // Checklist ticks are kept when leaving a step backwards.
      if (flow.step === "follow_up" && checked.join() !== activeApp.completed_follow_ups.join()) {
        await save(program, { stage, completed_follow_ups: checked });
      }
      if (previousStep === "update_information") {
        if (loadedProgramRef.current === program) {
          const prevScreens = visibleScreens(questions, answers);
          if (prevScreens.length > 0) {
            setStepIndex(prevScreens.length - 1);
            setErrors({});
            setFlow({ step: "questions", program, questions });
          } else {
            setFlow({ step: "documents", program });
          }
        } else {
          await loadQuestions(activeApp, "questions", Number.MAX_SAFE_INTEGER, uploadSession.current, { showLoading: false });
        }
      } else if (previousStep === "gather_documents") {
        if (loadedProgramRef.current === program) {
          setStepIndex(0);
          setFlow({ step: "documents", program });
        } else {
          await loadQuestions(activeApp, "documents", 0, uploadSession.current, { showLoading: false });
        }
      } else if (previousStep === "review_forms") await showPreview(program);
      else if (previousStep === "follow_up") {
        setChecked(activeApp.completed_follow_ups);
        setFlow({ step: "follow_up", program });
      }
    }, "Could not open the previous step. Please try again.");
  }

  return {
    apps, recipientName, recipientCitizenshipStatus, loading: Boolean(caseId && loadedCase !== caseId), activeApp, flow, failure, busy,
    answers, errors, stepIndex, screens, currentScreen, checked: flow.step === "documents" ? documentChecks : checked, setChecked,
    filledFrom, documents, addDocuments, removeDocument: (id: string) => setDocuments((prev) => prev.filter((d) => d.id !== id)),
    accountUploads, legacyCount: legacy.length, importLegacyUploads, completedUploads, uploads, uploadFor, deleteUpload, retryUpload, toggleDocumentChecked, flaggedDocuments,
    showMissing: triedToContinue && documentsMissing, showFlagged: triedToContinue && flaggedDocuments.length > 0,
    start, answer, next, continueFromDocuments, readingDocuments, download, followUp, saveFollowUps, updateStatus,
    previousStep, nextStep, currentStep: step, goToPreviousStep, goToNextStep, stepComplete,
    reopenPreview: () => { if (activeApp) void run(() => showPreview(activeApp.program), "Could not open your forms. Please try again."); },
    back: () => {
      setErrors({});
      if (stepIndex === 0) goToPreviousStep();
      else setStepIndex((index) => index - 1);
    },
    close: () => { uploadSession.current += 1; loadedProgramRef.current = null; clearUploads(); setFailure(""); setFlow({ step: "list" }); },
  };
}
