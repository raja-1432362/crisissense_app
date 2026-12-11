// Minimal IndexedDB wrapper for the durable local outbox (SRS 9.2).
const NAME = 'crisissense', STORE = 'outbox';
function open() {
  return new Promise((res, rej) => {
    const r = indexedDB.open(NAME, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE, { keyPath: 'id' });
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}
async function tx(mode, fn) {
  const db = await open();
  return new Promise((res, rej) => {
    const t = db.transaction(STORE, mode);
    const out = fn(t.objectStore(STORE));
    t.oncomplete = () => res(out.result);
    t.onerror = () => rej(t.error);
    t.onabort = () => rej(t.error);
  });
}
export const putItem = (item) => tx('readwrite', (s) => s.put(item));
export const allItems = () => tx('readonly', (s) => s.getAll());
export const delItem = (id) => tx('readwrite', (s) => s.delete(id));
export const clearItems = () => tx('readwrite', (s) => s.clear());
