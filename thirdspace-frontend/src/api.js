import { auth } from './firebase';

export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

// Sends the Firebase ID token with every request. getIdToken() refreshes it
// automatically when it is close to expiring, so long sessions keep working.
export async function apiFetch(path, options = {}) {
  const user = auth.currentUser;

  let token = null;
  if (user) {
    try {
      token = await user.getIdToken();
    } catch {
      throw new TypeError('Could not verify your login. Check your connection.');
    }
  }

  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });

  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const err = new Error(typeof data.detail === 'string' ? data.detail : 'Request failed');
    err.status = res.status;
    throw err;
  }
  return res.json();
}