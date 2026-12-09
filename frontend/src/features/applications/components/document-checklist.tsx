"use client";

import { ChevronRight } from "lucide-react";

export interface ChecklistItem {
  /** The value stored in the checked list; also the item's display label. */
  key: string;
  label: string;
}

/**
 * A checklist of documents. Each row has a checkbox and opens a details panel when clicked.
 * Mandatory and optional documents use the same row, so they read and behave the same.
 */
export function DocumentChecklist({ items, checked, uploaded, disabled, onToggle, onOpen }: {
  items: ChecklistItem[];
  checked: string[];
  /** Keys with a document already uploaded, shown as a hint on the row. */
  uploaded: Set<string>;
  disabled: boolean;
  onToggle: (key: string, selected: boolean) => void;
  onOpen: (key: string) => void;
}) {
  return (
    <ul className="divide-y rounded-lg border bg-card">
      {items.map((item) => (
        <li key={item.key} className="flex items-center gap-3 pl-4">
          <input
            type="checkbox"
            className="size-4 shrink-0 accent-primary"
            aria-label={item.label}
            checked={checked.includes(item.key)}
            disabled={disabled}
            onChange={(event) => onToggle(item.key, event.target.checked)}
          />
          <button type="button" onClick={() => onOpen(item.key)}
            className="flex flex-1 items-center justify-between gap-3 py-4 pr-4 text-left hover:text-primary">
            <span>
              {item.label}
              {uploaded.has(item.key) && <span className="ml-2 text-sm text-muted-foreground">Uploaded</span>}
            </span>
            <ChevronRight aria-hidden="true" className="size-5 shrink-0 text-muted-foreground" />
          </button>
        </li>
      ))}
    </ul>
  );
}
