"use client";

import { AlertTriangle, ChevronRight } from "lucide-react";

export interface ChecklistItem {
  /** The value stored in the checked list; also the item's display label. */
  key: string;
  label: string;
}

/**
 * A checklist of documents. Each row has a checkbox and opens a details panel when clicked.
 * Mandatory and optional documents use the same row, so they read and behave the same.
 */
export function DocumentChecklist({ items, reviewable, completed, flagged, disabled, onToggle, onOpen }: {
  items: ChecklistItem[];
  reviewable: Set<string>;
  /** Keys whose upload is completed cleanly (or confirmed after review). */
  completed?: Set<string>;
  /** Keys whose uploaded document has a validation or name-mismatch flag. */
  flagged?: Set<string>;
  disabled: boolean;
  onToggle: (key: string, selected: boolean) => void;
  onOpen: (key: string) => void;
}) {
  return (
    <ul className="divide-y rounded-lg border bg-card">
      {items.map((item) => {
        const hasFlag = flagged?.has(item.key) ?? false;
        const isCompleted = !hasFlag && (completed?.has(item.key) ?? false);
        return (
          <li key={item.key}
            className={`group flex items-center gap-3 pl-4 transition-[background-color,box-shadow] duration-200 first:rounded-t-lg last:rounded-b-lg hover:shadow-[inset_3px_0_0_var(--primary)] ${isCompleted ? "bg-[#e7eeea] text-foreground/85 hover:bg-[#dde6e1]" : "hover:bg-muted/40"}`}>
            <input
              type="checkbox"
              className="size-4 shrink-0 accent-primary"
              aria-label={item.label}
              checked={isCompleted}
              disabled={disabled || !reviewable.has(item.key)}
              onChange={(event) => onToggle(item.key, event.target.checked)}
            />
            <button type="button" onClick={() => onOpen(item.key)}
              className="flex flex-1 items-center justify-between gap-3 py-2 pr-4 text-left hover:text-primary">
              <span className="flex flex-wrap items-center gap-2">
                <span>{item.label}</span>
                {hasFlag && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                    <AlertTriangle aria-hidden="true" className="size-3" />
                    Needs review
                  </span>
                )}
              </span>
              <ChevronRight aria-hidden="true" className="size-5 shrink-0 text-muted-foreground transition-transform duration-200 group-hover:text-primary motion-safe:group-hover:translate-x-1" />
            </button>
          </li>
        );
      })}
    </ul>
  );
}
