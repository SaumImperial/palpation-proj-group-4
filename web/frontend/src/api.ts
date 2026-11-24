// Everything the browser knows about the server: the data shapes and the calls.

export interface Settings {
  forceUnit: string; contactForce: number; lightMax: number; mediumMax: number; forceAxisMax: number;
  fingerRadius: number; defaultTrail: number; speeds: number[];
  handNames: Record<string, string>; handColours: Record<string, string>;
  levelColours: Record<string, string>; missedColour: string; lumpColour: string; ghostColour: string;
  appName: string; padColours: [string, string]; padDisplayMax: number;
}
export interface ExamInfo { id: string; participant: string; level: string; mode: string; title: string; hasPad: boolean }
export interface VersionInfo { key: string; label: string; available: boolean }
export interface Breast { key: string; label: string; cx: number; cz: number; radius: number }
export interface Lump { id: number; x: number; z: number; radius: number }
export interface GridInfo { x0: number; z0: number; cell: number; nx: number; nz: number; anyBreast: number[] }
export interface PadInfo { x0: number; z0: number; pitch: number; rows: number; cols: number }
export interface MetricInfo { key: string; label: string; unit: string; decimals: number; group: string }
export interface Dataset {
  folder: string; problems: string[]; settings: Settings;
  version: string; versions: VersionInfo[]; hasLumps: boolean;
  exams: ExamInfo[]; breasts: Breast[]; lumps: Lump[]; grid: GridInfo; pad: PadInfo; catalogue: MetricInfo[];
}
export interface Surface {
  x0: number; dx: number; z0: number; dz: number; nx: number; nz: number; height: number[]; body: number[] | null;
}
export type Metrics = Record<string, number | null>;
export interface Phase { breast: string; label: string; start: number; end: number }
export interface Exam {
  id: string; title: string; level: string; mode: string; duration: number;
  hasPad: boolean;                       // a pressure-pad file exists for this examination
  samples: Record<string, number[]>;     // t, dt, x1 y1 z1 f1, x2 y2 z2 f2
  phases: Phase[]; presses: number; metrics: Metrics; tips: string[];
  dwell: number[];                       // seconds of contact per coverage cell, whole examination
  firstTouch: number[];                  // time each cell was first touched, -1 = never
  peak: number[];                        // hardest press per coverage cell, 0 = never touched
  checklist: Check[];
  coverageCurve: { t: number[]; pct: number[] };
  transcript: TranscriptEvent[];         // what the examiner said; empty when there is no transcript
}
export interface Check { label: string; passed: boolean; detail: string }
export interface TranscriptEvent { time: number; kind: string; label: string; where: string; note: string }
export interface StyleGroup { id: number; name: string; traits: string[]; members: string[] }
export interface Styles {
  points: { id: string; x: number; y: number; group: number }[];
  groups: StyleGroup[]; leftOut: string[]; features: string[]; explained: number[]; axes?: string[];
}
export interface TimeEvent { label: string; time: number | null }
export interface TableData { rows: Record<string, string | number | null>[]; groups: Record<string, string | number | null>[] }

/** An error with a plain message and a "what to do" hint, ready to show to the user. */
export class ApiError extends Error {
  constructor(message: string, public hint = "") { super(message); }
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError("The app's server is not responding.",
      "Check the server window is still open, then reload this page.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(body.message ?? "Something unexpected went wrong.", body.hint ?? "Reload the page and try again.");
  }
  return response;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  return (await send(path, init)).json() as Promise<T>;
}

const q = (trim: boolean) => (trim ? "?trim=true" : "");

export const api = {
  /** The study data in data/real, in one of its three versions. */
  openStudy: (version = "raw") => call<Dataset>(`/api/study?version=${encodeURIComponent(version)}`, { method: "POST" }),
  /** Reload the open folder in another version. */
  changeVersion: (version: string) => call<Dataset>(`/api/version?version=${encodeURIComponent(version)}`, { method: "POST" }),
  status: () => call<{ loaded: boolean; version: string }>("/api/status"),
  dataset: () => call<Dataset>("/api/dataset"),
  upload: (files: File[], version = "raw") => {
    const form = new FormData();
    for (const f of files) form.append("files", f, f.name);
    return call<Dataset>(`/api/upload?version=${encodeURIComponent(version)}`, { method: "POST", body: form });
  },
  surface: () => call<Surface | null>("/api/surface"),
  exam: (id: string, trim: boolean) => call<Exam>(`/api/exams/${encodeURIComponent(id)}${q(trim)}`),
  /** Pad frames as bytes: one per sensor, one frame per sample, rows then columns. */
  padFrames: async (id: string, trim: boolean) =>
    new Uint8Array(await (await send(`/api/exams/${encodeURIComponent(id)}/pad${q(trim)}`)).arrayBuffer()),
  reportUrl: (id: string, trim: boolean) => `/api/exams/${encodeURIComponent(id)}/report.pdf${q(trim)}`,
  allReportsUrl: (trim: boolean) => `/api/reports.zip${q(trim)}`,
  styles: (trim: boolean) => call<Styles>(`/api/analysis/styles${q(trim)}`),
  // all-examinations table, senior average, jump-to events and notes
  table: (trim: boolean) => call<TableData>(`/api/teaching/table${q(trim)}`),
  reference: (trim: boolean) => call<Metrics | null>(`/api/teaching/reference${q(trim)}`),
  events: (id: string, trim: boolean) => call<TimeEvent[]>(`/api/teaching/exams/${encodeURIComponent(id)}/events${q(trim)}`),
  note: (id: string) => call<{ text: string }>(`/api/teaching/notes/${encodeURIComponent(id)}`),
  saveNote: (id: string, text: string) => call<{ ok: boolean }>(`/api/teaching/notes/${encodeURIComponent(id)}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
  }),
};
