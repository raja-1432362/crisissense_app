export const API_BASE = import.meta.env.VITE_API_BASE || '/api/v1';

const SESSION_TTL_MS = 30 * 60 * 1000;

export function getAuth() {
  const exp = Number(localStorage.getItem('cs-exp') || '0');
  if (exp && Date.now() > exp) {
    clearAuth();
    return { token: null, role: null, user: null };
  }
  return {
    token: localStorage.getItem('cs-token'),
    role: localStorage.getItem('cs-role'),
    user: localStorage.getItem('cs-user'),
  };
}

export function setAuth(token: string, role: string, user: string) {
  localStorage.setItem('cs-token', token);
  localStorage.setItem('cs-role', role);
  localStorage.setItem('cs-user', user);
  localStorage.setItem('cs-exp', String(Date.now() + SESSION_TTL_MS));
}

export function clearAuth() {
  const note = sessionStorage.getItem('cs-unsaved-note');
  localStorage.removeItem('cs-token');
  localStorage.removeItem('cs-role');
  localStorage.removeItem('cs-user');
  localStorage.removeItem('cs-exp');
  sessionStorage.clear();
  if (note) sessionStorage.setItem('cs-unsaved-note', note);
}

export async function apiFetch<T = unknown>(path: string, opts: RequestInit = {}): Promise<T> {
  const { token, role, user } = getAuth();
  const doFetch = (tok: string | null) =>
    fetch(`${API_BASE}${path}`, {
      ...opts,
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(tok ? { Authorization: `Bearer ${tok}` } : {}),
        ...(opts.headers || {}),
      },
    });

  let r = await doFetch(token);
  if (r.status === 401 && token) {
    // Try refresh token cookie before logging out
    const ref = await fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    }).catch(() => null);
    if (ref && ref.ok) {
      const refData = (await ref.json()) as { token?: string };
      if (refData.token && role && user) {
        setAuth(refData.token, role, user);
        r = await doFetch(refData.token);
      }
    }
  }
  if (r.status === 401 && token) {
    clearAuth();
    throw new Error('Session expired. Unsaved notes are preserved locally; please sign in again.');
  }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${r.status})`);
  }
  return body as T;
}
