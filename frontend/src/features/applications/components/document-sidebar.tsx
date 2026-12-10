"use client";

import { AlertTriangle, CheckCircle2, FileText, ShieldCheck, Upload, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import type { CardValidation, NameMismatch } from "@/features/applications/api";
import { DocumentGuideDetails } from "@/features/applications/components/document-guide-item";
import type { DocumentGuide } from "@/features/applications/document-guide";

const MAX_BYTES = 10 * 1024 * 1024;
const ACCEPT = "application/pdf,image/jpeg,image/png";

/** The last document uploaded for a checklist item, kept for preview. */
export interface DocumentUpload {
  name: string;
  /** Object URL for the file, used for the preview. */
  previewUrl: string;
  type: string;
  /** Set when names found on the uploaded document do not match care recipient or caregiver. */
  nameMismatch?: NameMismatch | null;
  /** Set when Azure AI Document Intelligence checked whether this upload matches the expected card type. */
  cardValidation?: CardValidation | null;
}

/** A right-side panel for one checklist item: what it is, where to get it, and an upload field. */
export function DocumentSidebar({ title, guide, upload, busy, onUpload, onClose }: {
  title: string;
  /** What the document is and where to find it, when a guide matches. */
  guide?: DocumentGuide;
  /** The last file uploaded for this item, if any. */
  upload?: DocumentUpload;
  busy: boolean;
  onUpload: (file: File) => void;
  onClose: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const panelRef = useRef<HTMLElement>(null);
  const [error, setError] = useState<string | null>(null);

  // Open the panel with focus moved into it, and close it on Escape.
  useEffect(() => {
    panelRef.current?.focus();
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  function handleFiles(list: FileList | null) {
    const file = list?.[0];
    if (!file) return;
    if (file.size > MAX_BYTES) {
      setError(`${file.name} is over 10 MB.`);
    } else {
      setError(null);
      onUpload(file);
    }
    if (inputRef.current) inputRef.current.value = "";
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <button type="button" aria-label="Close" className="absolute inset-0 bg-foreground/30" onClick={onClose} />
      <aside ref={panelRef} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
        className="relative flex h-full w-full max-w-md flex-col gap-5 overflow-y-auto border-l bg-card p-6 shadow-xl outline-none">
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-xl font-medium text-foreground">{title}</h2>
          <Button variant="ghost" size="icon-sm" aria-label="Close" onClick={onClose}>
            <X aria-hidden="true" />
          </Button>
        </div>

        {guide ? <DocumentGuideDetails guide={guide} /> : (
          <p className="text-sm text-muted-foreground">Upload this document when you have it.</p>
        )}

        <div className="space-y-3 border-t pt-5">
          <input ref={inputRef} type="file" accept={ACCEPT} className="sr-only" tabIndex={-1}
            aria-label={`Upload ${title}`} onChange={(e) => handleFiles(e.target.files)} />
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="outline" disabled={busy} onClick={() => inputRef.current?.click()}>
              <Upload aria-hidden="true" /> {upload ? "Replace document" : "Upload document"}
            </Button>
            <span className="text-xs text-muted-foreground">PDF, JPG or PNG, up to 10 MB</span>
          </div>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}

          {upload && (
            <div className="space-y-3">
              <p className="flex items-center gap-2 text-sm text-foreground">
                {upload.nameMismatch || (upload.cardValidation && (!upload.cardValidation.valid_card || upload.cardValidation.expired)) ? (
                  <AlertTriangle aria-hidden="true" className="size-4 shrink-0 text-amber-600" />
                ) : (
                  <CheckCircle2 aria-hidden="true" className="size-4 shrink-0 text-primary" />
                )}
                <span className="truncate">{upload.name}</span>
              </p>
              {upload.cardValidation && (!upload.cardValidation.valid_card || upload.cardValidation.expired) && (
                <div
                  role="alert"
                  className="space-y-1.5 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
                >
                  <p className="flex items-center gap-1.5 font-medium">
                    <AlertTriangle aria-hidden="true" className="size-4 shrink-0 text-amber-700" />
                    {upload.cardValidation.expired
                      ? "Expired document flag"
                      : ["photo_id", "social_security_card", "health_insurance_card"].includes(upload.cardValidation.expected_card_type)
                        ? "Card check flag"
                        : "Document check flag"}
                  </p>
                  <p className="text-xs leading-relaxed text-amber-900">
                    {upload.cardValidation.message}
                  </p>
                </div>
              )}
              {upload.cardValidation && upload.cardValidation.valid_card && !upload.cardValidation.expired && (
                <p className="flex items-center gap-1.5 text-xs text-primary">
                  <ShieldCheck aria-hidden="true" className="size-3.5 shrink-0" />
                  <span>{upload.cardValidation.message}</span>
                </p>
              )}
              {upload.nameMismatch && (
                <div
                  role="alert"
                  className="space-y-1.5 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
                >
                  <p className="flex items-center gap-1.5 font-medium">
                    <AlertTriangle aria-hidden="true" className="size-4 shrink-0 text-amber-700" />
                    Name mismatch flag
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
                </div>
              )}
              <DocumentPreview upload={upload} />
            </div>
          )}
        </div>

        <div className="mt-auto flex justify-end border-t pt-5">
          <Button onClick={onClose}>Done</Button>
        </div>
      </aside>
    </div>
  );
}

/** A preview of the uploaded file: images inline, PDFs and other types as an icon. */
function DocumentPreview({ upload }: { upload: DocumentUpload }) {
  if (upload.type.startsWith("image/")) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img src={upload.previewUrl} alt={`Preview of ${upload.name}`}
        className="max-h-80 w-full rounded-lg border object-contain" />
    );
  }
  if (upload.type === "application/pdf") {
    return <iframe src={`${upload.previewUrl}#toolbar=0&navpanes=0`} title={`Preview of ${upload.name}`}
      className="h-80 w-full rounded-lg border" />;
  }
  return (
    <div className="flex items-center gap-2 rounded-lg border bg-muted/40 p-4 text-sm text-muted-foreground">
      <FileText aria-hidden="true" className="size-5 shrink-0" />
      No preview available for this file type.
    </div>
  );
}
