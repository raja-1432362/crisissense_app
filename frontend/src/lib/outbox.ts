export interface OutboxItem {
  id: string;
  created: number;
  state:
    | 'saved_local'
    | 'waiting'
    | 'uploading'
    | 'received'
    | 'processing'
    | 'under_review'
    | 'action_recorded'
    | 'rejected';
  attempts: number;
  media: Blob | null;
  mediaDone: boolean;
  receipt?: {
    report_id: string;
    token: string;
    ref?: string;
    at: string;
  };
  followUps?: string[];
  clarifications?: { id: string; text: string; sent_at: string; replies?: { text: string; version: number }[] }[];
  payload: {
    idempotency_key: string;
    text: string;
    language_hint: string;
    for_other: boolean;
    relationship_to_affected: string | null;
    reporter_gps: { lat: number; lon: number; accuracy_m?: number } | null;
    incident_location_clue: string | null;
    confirmed_place_id: string | null;
    source_device: string;
    client_created_at: string;
  };
}

const NAME = 'crisissense';
const STORE = 'outbox';

function openDB(): Promise<IDBDatabase> {
  return new Promise((res, rej) => {
    const r = indexedDB.open(NAME, 1);
    r.onupgradeneeded = () => {
      if (!r.result.objectStoreNames.contains(STORE)) {
        r.result.createObjectStore(STORE, { keyPath: 'id' });
      }
    };
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

async function tx<T>(mode: IDBTransactionMode, fn: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await openDB();
  return new Promise((res, rej) => {
    const t = db.transaction(STORE, mode);
    const out = fn(t.objectStore(STORE));
    t.oncomplete = () => res(out.result);
    t.onerror = () => rej(t.error);
    t.onabort = () => rej(t.error);
  });
}

export const putOutboxItem = (item: OutboxItem) => tx('readwrite', (s) => s.put(item));
export const allOutboxItems = () => tx<OutboxItem[]>('readonly', (s) => s.getAll());
export const delOutboxItem = (id: string) => tx('readwrite', (s) => s.delete(id));
export const clearOutboxItems = () => tx('readwrite', (s) => s.clear());
