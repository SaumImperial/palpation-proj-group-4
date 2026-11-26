/**
 * Thin client for the backend. One function per endpoint; the response
 * shapes are defined by api/schemas.py.
 *
 * Every FastAPI route lives under `/api/py`. In development Next.js proxies
 * that prefix to uvicorn on port 8000 (see next.config.js), so by default the
 * client talks to the page's own origin and the login cookie just works.
 *
 * Every failed request rejects with an Error carrying `status` (the HTTP
 * status code, or 0 when the backend could not be reached at all).
 */

/** Backend origin. Empty (default) -> same origin as the page; set NEXT_PUBLIC_API_URL to call uvicorn directly. */
export const API_URL = process.env.NEXT_PUBLIC_API_URL || '';
export const API_PREFIX = '/api/py';

function base() {
  if (API_URL) return API_URL;
  return typeof window !== 'undefined' ? window.location.origin : 'http://localhost:3000';
}

/** Absolute URL of an API path such as `/sessions`. */
export function apiUrl(path) {
  return new URL(API_PREFIX + path, base());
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
  const url = apiUrl(path);
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null) url.searchParams.set(k, v);
  }
  let res;
  try {
    res = await fetch(url, { credentials: 'include' });
  } catch (cause) {
    throw networkError(cause, url.pathname);
  }
  if (res.status === 401) notifyUnauthorised();
  if (!res.ok) throw httpError(res, url.pathname);
  return res.json();
}

const unauthorisedListeners = new Set();
/** Called with no arguments whenever any request answers 401 (session expired or not logged in). */
export function onUnauthorised(fn) {
  unauthorisedListeners.add(fn);
  return () => unauthorisedListeners.delete(fn);
}
function notifyUnauthorised() {
  unauthorisedListeners.forEach((fn) => fn());
}

export async function login(username, password) {
  const res = await fetch(apiUrl('/auth/login'), {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) throw httpError(res, '/auth/login');
  return res.json();
}

export async function logout() {
  await fetch(apiUrl('/auth/logout'), { method: 'POST', credentials: 'include' });
}

/** Resolves to {username, auth_required}, or null when not logged in. */
export async function getMe() {
  const res = await fetch(apiUrl('/auth/me'), { credentials: 'include' });
  if (res.status === 401) return null;
  if (!res.ok) throw httpError(res, '/auth/me');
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

/** URL of the session's video (served by the backend, cookie-protected). */
export function videoUrl(id) {
  return apiUrl(`/sessions/${encodeURIComponent(id)}/video`).toString();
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
  const url = apiUrl('/sessions');
  let res;
  try {
    res = await fetch(url, { method: 'POST', body: form, credentials: 'include' });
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

/** Search-pattern analysis of one session: regions, directions, episodes, phases (api/patterns.py). */
export function getPatterns(sessionId) {
  return getJson(`/sessions/${encodeURIComponent(sessionId)}/patterns`);
}

/** The session's trajectory as three orthographic PNG views (base64). */
export function getPathImages(sessionId, size = 64) {
  return getJson(`/sessions/${encodeURIComponent(sessionId)}/path_images`, { size });
}

/** Motion motifs and session-to-session distances over every session (api/ml.py). Slow on first call. */
export function getSimilarity() {
  return getJson('/analysis/similarity');
}

/** Clips under data/videos with duration, creation time and the sessions they are mapped to. */
export function listVideos() {
  return getJson('/videos');
}

/** Map `videoFile` (or null to unmap) and the offset to a session; returns the updated session. */
export async function assignVideo(sessionId, videoFile, offsetS) {
  const url = apiUrl(`/sessions/${encodeURIComponent(sessionId)}/video`);
  let res;
  try {
    res = await fetch(url, { method: 'PUT', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ video_file: videoFile, video_offset_s: offsetS }) });
  } catch (cause) {
    throw networkError(cause, url.pathname);
  }
  if (res.status === 401) notifyUnauthorised();
  if (!res.ok) throw httpError(res, url.pathname);
  return res.json();
}
