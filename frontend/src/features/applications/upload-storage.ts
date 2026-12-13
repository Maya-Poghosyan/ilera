import type { CardValidation, NameMismatch } from "@/features/applications/api";
import type { Answers } from "@/features/intake/schema";

/** Client-side persisted upload for one application checklist slot (Zero-PHI: never stored on server). */
export interface StoredApplicationUpload {
  caseId: string;
  program: string;
  item: string;
  file: Blob;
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

export async function listApplicationUploads(caseId: string, program: string): Promise<StoredApplicationUpload[]> {
  if (!hasIndexedDb()) return [];
  return transact<StoredApplicationUpload[]>("readonly", (store) => store.index("by-app").getAll([caseId, program]));
}

export async function saveApplicationUpload(record: StoredApplicationUpload): Promise<void> {
  if (!hasIndexedDb()) return;
  await transact("readwrite", (store) => store.put({ ...record, updatedAt: record.updatedAt ?? Date.now() }));
}

export async function updateApplicationUploadConfirmation(
  caseId: string,
  program: string,
  item: string,
  confirmed: boolean,
): Promise<void> {
  if (!hasIndexedDb()) return;
  const existing = await transact<StoredApplicationUpload | undefined>(
    "readonly",
    (store) => store.get([caseId, program, item]),
  );
  if (!existing) return;
  await saveApplicationUpload({ ...existing, confirmed, updatedAt: Date.now() });
}

export async function deleteApplicationUpload(caseId: string, program: string, item: string): Promise<void> {
  if (!hasIndexedDb()) return;
  await transact("readwrite", (store) => store.delete([caseId, program, item]));
}
