// The ONLY thing persisted in browser storage is the session_id.
// Transcript, offers and scenario data always come fresh from the API.

const KEY = "mbaretrade.session_id";

export function loadSessionId(): string | null {
  try {
    const v = window.localStorage.getItem(KEY);
    return v && /^[A-Za-z0-9_-]{1,128}$/.test(v) ? v : null;
  } catch {
    return null;
  }
}

export function saveSessionId(id: string): void {
  try {
    window.localStorage.setItem(KEY, id);
  } catch {
    /* storage unavailable: session just won't resume after reload */
  }
}

export function clearSessionId(): void {
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}
