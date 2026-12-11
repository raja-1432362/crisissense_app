export const API_BASE = import.meta.env.VITE_API_BASE || '/api/v1';

export function getAuth() {
  return {
    token: sessionStorage.getItem('cs-token'),
    role: sessionStorage.getItem('cs-role'),
    user: sessionStorage.getItem('cs-user'),
  };
}

export function setAuth(token: string, role: string, user: string) {
  sessionStorage.setItem('cs-token', token);
  sessionStorage.setItem('cs-role', role);
  sessionStorage.setItem('cs-user', user);
}

export function clearAuth() {
  const note = sessionStorage.getItem('cs-unsaved-note');
  sessionStorage.clear();
  if (note) sessionStorage.setItem('cs-unsaved-note', note);
}

export async function apiFetch<T = unknown>(path: string, opts: RequestInit = {}): Promise<T> {
  const { token } = getAuth();
  const r = await fetch(`${API_BASE}${path}`, {
    ...opts,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(opts.headers || {}),
    },
  });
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
