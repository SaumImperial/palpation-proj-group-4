// Errors and notices: every one goes to the browser console (with the details) and to the banner
// at the top of the page (in plain words). components/shell/ErrorBanner.tsx listens here.

export interface Notice { id: number; kind: "error" | "warning"; message: string; hint: string }

type Listener = (notices: Notice[]) => void;
let notices: Notice[] = [];
let nextId = 1;
const listeners = new Set<Listener>();

function publish(): void { listeners.forEach((l) => l(notices)); }

export function onNotices(fn: Listener): () => void {
  listeners.add(fn);
  fn(notices);
  return () => { listeners.delete(fn); };
}

export function showNotice(kind: Notice["kind"], message: string, hint = ""): void {
  if (notices.some((n) => n.message === message && n.hint === hint)) return;   // no duplicates
  notices = [...notices, { id: nextId++, kind, message, hint }].slice(-4);
  publish();
}

export function dismissNotice(id: number): void {
  notices = notices.filter((n) => n.id !== id);
  publish();
}

export function clearNotices(): void {
  notices = [];
  publish();
}

/** Log a failed request to the console with everything we know; returns the error so callers can throw it. */
export function reportError<E extends Error & { path?: string; status?: number }>(err: E, details?: unknown): E {
  console.error(`[palpation] ${err.path ?? ""} failed${err.status ? ` (${err.status})` : ""}: ${err.message}`, details ?? "");
  return err;
}

/** Show an error in the banner: plain words and what to do. The details go to the console. */
export function showError(err: unknown): void {
  const e = err as { message?: string; hint?: string; status?: number; name?: string } | null;
  if (e && typeof e === "object" && "hint" in e) {
    if (e.status === 401) return;           // the sign-in screen takes over
    showNotice("error", e.message ?? "Something went wrong.", e.hint ?? "");
    return;
  }
  console.error("[palpation] unexpected error", err);
  showNotice("error", "Something unexpected went wrong.", "Reload the page. The details are in the browser console.");
}

/** Run an async handler; any failure goes to the banner and the console. */
export function guard(fn: () => Promise<void> | void): void {
  Promise.resolve().then(fn).catch(showError);
}
