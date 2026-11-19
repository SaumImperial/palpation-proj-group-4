/**
 * Thin client for the backend. One function per endpoint; the response
 * shapes are defined by backend/app/api/schemas.py.
 *
 * Every failed request rejects with an Error carrying `status` (the HTTP
 * status code, or 0 when the backend could not be reached at all).
 */

const envUrl = import.meta.env ? import.meta.env.VITE_API_URL : undefined;
/** Backend origin. Unset -> local FastAPI; empty string -> same origin as the page (proxy / production). */
export const API_URL = envUrl === undefined ? 'http://localhost:8000' : envUrl;

function base() {
  if (API_URL) return API_URL;
  return typeof window !== 'undefined' ? window.location.origin : 'http://localhost:8000';
}

function httpError(res, pathname) {
  const err = new Error(`${res.status} ${res.statusText} for ${pathname}`);
  err.status = res.status;
  return err;
}

function networkError(cause, pathname) {
  const err = new Error(`Could not reach the backend at ${base()} (${pathname})`);
  err.status = 0;
  err.cause = cause;
  return err;
}

async function getJson(path, params = {}) {
  const url = new URL(path, base());
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null) url.searchParams.set(k, v);
  }
  let res;
  try {
    res = await fetch(url);
  } catch (cause) {
    throw networkError(cause, url.pathname);
  }
  if (!res.ok) throw httpError(res, url.pathname);
  return res.json();
}

export function getHealth() {
  return getJson('/health');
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

const pathCache = new Map();
/** Finger path, memoised per session and finger (thumbnails request many at once). */
export function getFingerPath(id, finger = 'right') {
  const key = `${id}|${finger}`;
  if (!pathCache.has(key)) {
    pathCache.set(
      key,
      getJson(`/sessions/${encodeURIComponent(id)}/path`, { finger }).catch((err) => {
        pathCache.delete(key);
        throw err;
      }),
    );
  }
  return pathCache.get(key);
}

export function getPadFrames(id, maxFrames = 600) {
  return getJson(`/sessions/${encodeURIComponent(id)}/pad_frames`, { max_frames: maxFrames });
}

/** Decode a PadFramesResponse's bytes once; frame k is bytes[k*n .. (k+1)*n). */
export function decodePadFrames(body) {
  const bin = typeof atob === 'function' ? atob(body.frames_b64) : Buffer.from(body.frames_b64, 'base64').toString('binary');
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
  const n = body.n_rows * body.n_cols;
  return { ...body, bytes, frameSize: n, nFrames: body.timestamps_s.length };
}

/** Frame k as n_rows arrays of n_cols values in `units`. */
export function padFrameGrid(decoded, k) {
  const { bytes, n_rows: rows, n_cols: cols, vmax } = decoded;
  const off = k * decoded.frameSize;
  const scale = vmax / 255;
  const grid = new Array(rows);
  for (let r = 0; r < rows; r += 1) {
    const row = new Array(cols);
    for (let c = 0; c < cols; c += 1) row[c] = bytes[off + r * cols + c] * scale;
    grid[r] = row;
  }
  return grid;
}

let bandsPromise = null;
/** Light / medium / deep force bands (fetched once). */
export function getPressureBands() {
  if (!bandsPromise) {
    bandsPromise = getJson('/config/pressure_bands').catch((err) => {
      bandsPromise = null;
      throw err;
    });
  }
  return bandsPromise;
}

let meshPromise = null;
/** The breast model surface (large, fetched once per page load). */
export function getMesh() {
  if (!meshPromise) {
    meshPromise = getJson('/model/mesh').catch((err) => {
      meshPromise = null;
      throw err;
    });
  }
  return meshPromise;
}

const sitesCache = new Map();
export function getSites(id, finger = 'both') {
  const key = `${id}|${finger}`;
  if (!sitesCache.has(key)) {
    sitesCache.set(
      key,
      getJson(`/sessions/${encodeURIComponent(id)}/sites`, { finger }).catch((err) => {
        sitesCache.delete(key);
        throw err;
      }),
    );
  }
  return sitesCache.get(key);
}

export function getFeatures() {
  return getJson('/analysis/features');
}

export function getGroups(by = 'experience_level') {
  return getJson('/analysis/groups', { by });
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
  const url = new URL('/sessions', base());
  let res;
  try {
    res = await fetch(url, { method: 'POST', body: form });
  } catch (cause) {
    throw networkError(cause, url.pathname);
  }
  if (!res.ok) {
    const err = httpError(res, url.pathname);
    try {
      const body = await res.json();
      if (body && body.detail) err.detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* body was not JSON */
    }
    throw err;
  }
  return res.json();
}
