/**
 * Thin client for the backend. One function per endpoint; the response
 * shapes are defined by backend/app/api/schemas.py.
 */

export const API_URL = (import.meta.env && import.meta.env.VITE_API_URL) || 'http://localhost:8000';

async function getJson(path, params = {}) {
  const url = new URL(path, API_URL);
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null) url.searchParams.set(k, v);
  }
  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText} for ${url.pathname}`);
  }
  return res.json();
}

export function listSessions() {
  return getJson('/sessions');
}

export function getSession(id) {
  return getJson(`/sessions/${encodeURIComponent(id)}`);
}

export function getHeatmap(id, kind = 'coverage') {
  return getJson(`/sessions/${encodeURIComponent(id)}/heatmap`, { kind });
}

export function getPressureSeries(id, source = 'pad_total') {
  return getJson(`/sessions/${encodeURIComponent(id)}/pressure`, { source });
}

export function getReport(id) {
  return getJson(`/sessions/${encodeURIComponent(id)}/report`);
}

export async function uploadSession(file, { participantId, role, experienceLevel, date, notes }) {
  const form = new FormData();
  form.append('file', file);
  form.append('participant_id', participantId);
  form.append('role', role);
  form.append('experience_level', experienceLevel);
  form.append('date', date);
  if (notes) form.append('notes', notes);
  const res = await fetch(new URL('/sessions', API_URL), { method: 'POST', body: form });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText} for /sessions`);
  return res.json();
}
