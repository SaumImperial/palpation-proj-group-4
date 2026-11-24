/** Pure formatting and classification helpers (no React, no DOM). */

/** Seconds -> "m:ss" (or "h:mm:ss" above an hour). */
export function formatDuration(seconds) {
  if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) return '–';
  const total = Math.max(0, Math.round(Number(seconds)));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = h > 0 ? String(m).padStart(2, '0') : String(m);
  return `${h > 0 ? `${h}:` : ''}${mm}:${String(s).padStart(2, '0')}`;
}

/** Fixed-digit number, thin-space thousands, dash for missing. */
export function formatNumber(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '–';
  return Number(value).toLocaleString('en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** ISO date "2021-09-08" -> "8 Sep 2021". */
export function formatDate(iso) {
  if (!iso) return '–';
  const d = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

/** "upper_outer" -> "Upper outer". */
export function humanise(key) {
  if (!key) return '';
  const s = String(key).replace(/_/g, ' ');
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/**
 * Map a request error to a UI state.
 *  - 'offline'      backend unreachable (status 0)
 *  - 'unavailable'  HTTP 501: that part of the pipeline is not written yet
 *  - 'not_found'    HTTP 404
 *  - 'error'        anything else
 */
export function classifyError(err) {
  const status = err && typeof err.status === 'number' ? err.status : undefined;
  if (status === 0) return 'offline';
  if (status === 501) return 'unavailable';
  if (status === 404) return 'not_found';
  return 'error';
}

/** Case-insensitive match of a session row against a search string. */
export function sessionMatches(session, query) {
  const q = (query || '').trim().toLowerCase();
  if (!q) return true;
  const hay = [
    session.id,
    session.participant && session.participant.id,
    session.participant && session.participant.role,
    session.participant && session.participant.experience_level,
    session.date,
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();
  return q.split(/\s+/).every((term) => hay.includes(term));
}
