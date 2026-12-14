"use client";

import { AlertTriangle, CheckCircle2, FileText, Loader2, Trash2, Upload, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { downloadUpload } from "@/features/applications/upload-storage";
import type { CardValidation, NameMismatch } from "@/features/applications/api";
import { DocumentGuideDetails } from "@/features/applications/components/document-guide-item";
import type { Answers } from "@/features/intake/schema";
import type { DocumentGuide } from "@/features/applications/document-guide";

const MAX_BYTES = 10 * 1024 * 1024;
const ACCEPT = "application/pdf,image/jpeg,image/png";

/** The last document uploaded for a checklist item, kept for preview. */
export interface DocumentUpload {
  browserOnly?: boolean;
  name: string;
  /** Original file/blob, kept so interrupted or failed checks can retry without re-picking. */
  file?: Blob;
  /** Object URL for the file, used for the preview. */
  previewUrl: string;
  type: string;
  /** Answers this item's documents filled in, cleared again if the upload is deleted. */
  filled: Answers;
  /** True while the server is reading and checking this uploaded document. */
  reading?: boolean;
  /** Briefly true right after a document passes the precheck. */
  acceptedFlash?: boolean;
  /** Set when names found on the uploaded document do not match care recipient or caregiver. */
  nameMismatch?: NameMismatch | null;
  /** Set when Azure AI Document Intelligence checked whether this upload matches the expected card type. */
  cardValidation?: CardValidation | null;
  /** Set when the document could not be read for autofill. */
  readError?: string | null;
}

/** Whether an upload has a card, document-type, expiry or name-mismatch flag to look at. */
export function needsReview({ nameMismatch, cardValidation }: Pick<DocumentUpload, "nameMismatch" | "cardValidation">): boolean {
  return Boolean(nameMismatch || (cardValidation && (!cardValidation.valid_card || cardValidation.expired)));
}

/** A right-side panel for one checklist item: what it is, where to get it, and an upload field. */
export function DocumentSidebar({ title, guide, upload, savedWithoutFile, confirmed = false, busy, onUpload, onDelete, onRetry, onConfirmChange, onClose }: {
  title: string;
  /** What the document is and where to find it, when a guide matches. */
  guide?: DocumentGuide;
  /** The last file uploaded for this item, if any. */
  upload?: DocumentUpload;
  savedWithoutFile?: boolean;
  /** Whether the user has confirmed a flagged document as the right file. */
  confirmed?: boolean;
  busy: boolean;
  onUpload: (file: File) => void;
  onDelete: () => void;
  onRetry?: () => void;
  onConfirmChange?: (confirmed: boolean) => void;
  onClose: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const panelRef = useRef<HTMLElement>(null);
  const closeTimerRef = useRef<number | null>(null);
  const readingRef = useRef(Boolean(upload?.reading));
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    readingRef.current = Boolean(upload?.reading);
  }, [upload?.reading]);

  const requestClose = useCallback(() => {
    if (closeTimerRef.current !== null) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      onClose();
      return;
    }
    setOpen(false);
    closeTimerRef.current = window.setTimeout(() => {
      closeTimerRef.current = null;
      onClose();
    }, 220);
  }, [onClose]);

  // Slide in on mount, move focus into the dialog, and close on Escape or Enter.
  useEffect(() => {
    panelRef.current?.focus();
    const frame = window.requestAnimationFrame(() => setOpen(true));
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        requestClose();
        return;
      }
      if (event.key === "Enter" && !readingRef.current && !event.metaKey && !event.ctrlKey && !event.altKey) {
        const target = event.target as HTMLElement | null;
        if (target?.closest("a, button, textarea, select, [contenteditable='true']")) return;
        event.preventDefault();
        requestClose();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      window.cancelAnimationFrame(frame);
      if (closeTimerRef.current !== null) {
        window.clearTimeout(closeTimerRef.current);
        closeTimerRef.current = null;
      }
      document.removeEventListener("keydown", onKey);
    };
  }, [requestClose]);

  function handleFiles(list: FileList | null) {
    const file = list?.[0];
    if (!file) return;
    if (file.size > MAX_BYTES) {
      setError(`${file.name} is over 10 MB.`);
    } else {
      setError(null);
      onUpload(file);
      panelRef.current?.focus();
    }
    if (inputRef.current) inputRef.current.value = "";
  }

  const uploadCompleted = Boolean(
    upload && !upload.reading && !upload.readError && (!needsReview(upload) || confirmed),
  );

  const triggerUploadButton = (
    <Button variant="outline" disabled={busy} onClick={() => inputRef.current?.click()}>
      <Upload aria-hidden="true" /> {upload ? "Replace document" : "Upload document"}
    </Button>
  );

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <button
        type="button"
        aria-label="Close"
        className={`absolute inset-0 bg-foreground/30 transition-opacity duration-200 motion-reduce:transition-none ${open ? "opacity-100" : "opacity-0"}`}
        onClick={requestClose}
      />
      <aside ref={panelRef} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
        className={`relative flex h-full w-full max-w-xl flex-col gap-3 overflow-y-auto border-l bg-card p-6 shadow-xl outline-none transition-transform duration-200 ease-out motion-reduce:transition-none ${open ? "translate-x-0" : "translate-x-full"}`}>
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-xl font-medium text-foreground">{title}</h2>
          <Button variant="ghost" size="icon-sm" aria-label="Close" onClick={requestClose}>
            <X aria-hidden="true" />
          </Button>
        </div>

        {guide ? <DocumentGuideDetails guide={guide} /> : !savedWithoutFile && (
          <p className="text-sm text-muted-foreground">Upload this document when you have it.</p>
        )}

        <div className="space-y-3">
          <input ref={inputRef} type="file" accept={ACCEPT} className="sr-only" tabIndex={-1}
            aria-label={`Upload ${title}`} onChange={(e) => handleFiles(e.target.files)} />
          {savedWithoutFile && (
            <p className="text-sm text-muted-foreground">
              Your checklist is complete for this item. To preview a file saved on another site, open that site in the original browser and move the file to your account when available.
            </p>
          )}
          {!upload && triggerUploadButton}
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}

          {upload && (
            <div className="space-y-3">
              <div className={`flex items-center gap-2 text-sm text-foreground ${uploadCompleted ? "rounded-lg bg-[#e7eeea] px-3 py-1.5" : ""}`}>
                {upload.reading ? (
                  <Loader2 aria-hidden="true" className="size-4 shrink-0 animate-spin text-primary" />
                ) : (
                  uploadCompleted && (
                    <CheckCircle2 aria-hidden="true" className="size-4 shrink-0 text-primary" />
                  )
                )}
                {!upload.reading && !upload.readError && !needsReview(upload) && upload.acceptedFlash ? (
                  <span className="min-w-0 flex-1 font-medium text-primary">Document accepted!</span>
                ) : (
                  <span className="min-w-0 flex-1 truncate">{upload.name}</span>
                )}
                <Button variant="ghost" size="icon-sm" aria-label={`Delete ${upload.name}`} disabled={busy}
                  onClick={() => { onDelete(); panelRef.current?.focus(); }}>
                  <Trash2 aria-hidden="true" />
                </Button>
              </div>
              {upload.browserOnly && <p className="text-sm text-muted-foreground">Saved only in this browser on this site.</p>}
              <DocumentPreview key={upload.previewUrl} upload={upload} />
              {upload.readError && (
                <div role="alert" className="space-y-2 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
                  <p>{upload.readError}</p>
                  {onRetry && upload.file && (
                    <Button type="button" variant="outline" size="sm" disabled={busy} onClick={onRetry}>
                      Retry check
                    </Button>
                  )}
                </div>
              )}
              {upload.cardValidation && (!upload.cardValidation.valid_card || upload.cardValidation.expired) && (
                <div
                  role="alert"
                  className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
                >
                  <p className="flex items-center gap-1.5 font-medium">
                    <AlertTriangle aria-hidden="true" className="size-4 shrink-0 text-amber-700" />
                    {upload.cardValidation.expired
                      ? "Expired document flag"
                      : "Possible error detected"}
                  </p>
                  <p className="text-xs leading-relaxed text-amber-900">
                    {upload.cardValidation.message}
                  </p>
                  {!upload.nameMismatch && onConfirmChange && (
                    <AcceptFlaggedCheckbox confirmed={confirmed} busy={busy} onChange={onConfirmChange} />
                  )}
                </div>
              )}
              {upload.nameMismatch && (
                <div
                  role="alert"
                  className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
                >
                  <p className="flex items-center gap-1.5 font-medium">
                    <AlertTriangle aria-hidden="true" className="size-4 shrink-0 text-amber-700" />
                    Are you sure this is the correct document?
                  </p>
                  <p className="text-xs leading-relaxed text-amber-900">
                    {upload.nameMismatch.message}
                  </p>
                  <dl className="space-y-0.5 text-xs text-amber-900">
                    <div>
                      <dt className="inline font-medium">On document: </dt>
                      <dd className="inline">{upload.nameMismatch.document_names.join(", ")}</dd>
                    </div>
                    {upload.nameMismatch.recipient_name && (
                      <div>
                        <dt className="inline font-medium">Care recipient: </dt>
                        <dd className="inline">{upload.nameMismatch.recipient_name}</dd>
                      </div>
                    )}
                    {upload.nameMismatch.caregiver_name && (
                      <div>
                        <dt className="inline font-medium">Caregiver: </dt>
                        <dd className="inline">{upload.nameMismatch.caregiver_name}</dd>
                      </div>
                    )}
                  </dl>
                  {onConfirmChange && (
                    <AcceptFlaggedCheckbox confirmed={confirmed} busy={busy} onChange={onConfirmChange} />
                  )}
                </div>
              )}
              {triggerUploadButton}
            </div>
          )}
          <p className="text-xs text-muted-foreground">PDF, JPG or PNG, up to 10 MB</p>
        </div>

        <div className="mt-auto flex justify-end pt-3">
          <Button disabled={Boolean(upload?.reading)} onClick={requestClose}>Done</Button>
        </div>
      </aside>
    </div>
  );
}

/** Checkbox allowing the caregiver to accept a flagged upload as the right document. */
function AcceptFlaggedCheckbox({ confirmed, busy, onChange }: {
  confirmed: boolean;
  busy: boolean;
  onChange: (confirmed: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-2 border-t border-amber-200/80 pt-2 text-xs font-medium text-amber-950">
      <input
        type="checkbox"
        className="size-4 shrink-0 accent-primary"
        checked={confirmed}
        disabled={busy}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span>Yes, accept this as the right document</span>
    </label>
  );
}

/** A preview of the uploaded file: images inline, PDFs and other types as an icon. */
function DocumentPreview({ upload }: { upload: DocumentUpload }) {
  const [url, setUrl] = useState(upload.file ? upload.previewUrl : "");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (upload.file) return;
    const controller = new AbortController();
    let objectUrl: string | undefined;
    void downloadUpload(upload.previewUrl, controller.signal).then(file => {
      if (controller.signal.aborted) return;
      objectUrl = URL.createObjectURL(file);
      setUrl(objectUrl);
    }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [upload.file, upload.previewUrl]);
  if (failed) return <p role="alert">Could not open the preview. Reopen the document to try again.</p>;
  if (!url) return <p role="status">Loading preview…</p>;
  if (upload.type.startsWith("image/")) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img src={url} alt={`Preview of ${upload.name}`}
        className="max-h-80 w-full rounded-lg border object-contain" />
    );
  }
  if (upload.type === "application/pdf") {
    return <iframe src={`${url}#toolbar=0&navpanes=0`} title={`Preview of ${upload.name}`}
      className="h-80 w-full rounded-lg border" />;
  }
  return (
    <div className="flex items-center gap-2 rounded-lg border bg-muted/40 p-4 text-sm text-muted-foreground">
      <FileText aria-hidden="true" className="size-5 shrink-0" />
      No preview available for this file type.
    </div>
  );
}
