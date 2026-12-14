import { request } from "@/lib/http";
import type { CardValidation, NameMismatch } from "@/features/applications/api";
import type { Answers } from "@/features/intake/schema";

/** A checklist slot downloaded through the authenticated API. */
export interface StoredApplicationUpload {
  id: string;
  caseId: string;
  program: string;
  item: string;
  file?: Blob;
  name: string;
  type: string;
  reading: boolean;
  filled: Answers;
  pages?: Record<string, number>;
  nameMismatch: NameMismatch | null;
  cardValidation: CardValidation | null;
  readError: string | null;
  confirmed?: boolean;
  updatedAt?: number;
}

const DB_NAME = "ilera-application-uploads";
const STORE_NAME = "uploads";

function hasIndexedDb(): boolean {
  return typeof indexedDB !== "undefined";
}

async function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => {
      const store = request.result.createObjectStore(STORE_NAME, { keyPath: ["caseId", "program", "item"] });
      store.createIndex("by-app", ["caseId", "program"]);
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function transact<T>(mode: IDBTransactionMode, action: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await openDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction(STORE_NAME, mode);
      const request = action(transaction.objectStore(STORE_NAME));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    db.close();
  }
}

// Read-only migration source. Never copy a local file to the account without consent.
export async function legacyUploads(caseId: string, program: string) {
  if (!hasIndexedDb() || (indexedDB.databases && !(await indexedDB.databases()).some(db => db.name === DB_NAME))) return [];
  return transact<NewUpload[]>("readonly", store => store.index("by-app").getAll([caseId, program]));
}

export function removeLegacyUpload(caseId: string, program: string, item: string) {
  return transact("readwrite", store => store.delete([caseId, program, item]));
}

function path(caseId: string, program: string) {
  return `/api/applications/${encodeURIComponent(caseId)}/${encodeURIComponent(program)}/uploads`;
}

type NewUpload = Omit<StoredApplicationUpload, "id"> & { file: Blob };

function metadata(record: Omit<StoredApplicationUpload, "id">) {
  const { item, name, reading, filled, pages, nameMismatch, cardValidation, readError, confirmed } = record;
  return JSON.stringify({ item, name, reading, filled, pages, nameMismatch, cardValidation, readError, confirmed });
}

export async function listApplicationUploads(caseId: string, program: string): Promise<StoredApplicationUpload[]> {
  const url = path(caseId, program);
  const records = await request<Omit<StoredApplicationUpload, "file" | "caseId" | "program">[]>(url);
  return Promise.all(records.map(async record => {
    // Download original bytes only for interrupted checks or retries. Other files load on preview.
    const file = record.reading || record.readError
      ? await downloadUpload(`${url}/${record.id}`) : undefined;
    return { ...record, caseId, program, file };
  }));
}

export function previewPath(record: StoredApplicationUpload) {
  return `${path(record.caseId, record.program)}/${record.id}`;
}

export async function downloadUpload(url: string, signal?: AbortSignal) {
  const response = await fetch(url, { cache: "no-store", signal });
  if (!response.ok) throw new Error("Document unavailable");
  return response.blob();
}

export async function saveApplicationUpload(record: NewUpload, previous?: string): Promise<StoredApplicationUpload> {
  const json = new TextEncoder().encode(metadata(record));
  const prefix = new ArrayBuffer(4);
  new DataView(prefix).setUint32(0, json.length);
  const url = path(record.caseId, record.program);
  const { id } = await request<{ id: string }>(previous ? `${url}?previous=${previous}` : url, {
    method: "POST", headers: { "content-type": "application/octet-stream" },
    body: new Blob([prefix, json, record.file]),
  });
  return { ...record, id };
}

export async function updateApplicationUpload(record: StoredApplicationUpload) {
  await request(`${path(record.caseId, record.program)}/${record.id}`, {
    method: "PATCH", body: metadata(record),
  });
}

export async function deleteApplicationUpload(record: StoredApplicationUpload) {
  await request(`${path(record.caseId, record.program)}/${record.id}`, { method: "DELETE" });
}
