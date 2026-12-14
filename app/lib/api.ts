// Everything the browser knows about the backend: the data shapes and one function per endpoint.
//
// Every FastAPI route lives under /api/py. In development Next.js proxies that prefix to uvicorn
// on port 8000 (next.config.js), so the page talks to its own origin and the login cookie just works.
// Set NEXT_PUBLIC_API_URL to call the backend on another host instead.

import { reportError } from "./log";

export interface Settings {
  forceUnit: string; contactForce: number; lightMax: number; mediumMax: number; forceAxisMax: number;
  fingerRadius: number; defaultTrail: number; speeds: number[];
  handNames: Record<string, string>; handColours: Record<string, string>;
  levelColours: Record<string, string>; missedColour: string; lumpColour: string; ghostColour: string;
  appName: string; padColours: [string, string]; padDisplayMax: number;
  viewer: { palpatedRadius: number; dentRadius: number; dentCore: number; glowDepth: number; trailSeconds: number };
}
/** A value the app estimated rather than got from the lab (api/config.py ESTIMATES). */
export interface Estimate {
  key: string; label: string; value: string; basis: string; usedFor: string;
  affects: string[];                     // measure key prefixes that depend on it
}
export interface ExamInfo { id: string; participant: string; level: string; mode: string; title: string; hasPad: boolean }
export interface VersionInfo { key: string; label: string; available: boolean }
export interface Breast { key: string; label: string; cx: number; cz: number; radius: number }
export interface Lump { id: number; x: number; z: number; radius: number }
export interface GridInfo { x0: number; z0: number; cell: number; nx: number; nz: number; anyBreast: number[] }
export interface PadInfo { x0: number; z0: number; pitch: number; rows: number; cols: number }
export interface MetricInfo { key: string; label: string; unit: string; decimals: number; group: string }
export interface Dataset {
  folder: string; problems: string[]; notes: string[]; settings: Settings;
  version: string; versions: VersionInfo[]; hasLumps: boolean;
  exams: ExamInfo[]; breasts: Breast[]; lumps: Lump[]; grid: GridInfo; pad: PadInfo; catalogue: MetricInfo[];
  estimates: Estimate[];
}
export interface Surface {
  x0: number; dx: number; z0: number; dz: number; nx: number; nz: number; height: number[]; body: number[] | null;
}
export type Metrics = Record<string, number | null>;
export interface Phase { breast: string; label: string; start: number; end: number }
export interface Exam {
  id: string; title: string; level: string; mode: string; duration: number;
  hasPad: boolean;                       // a pressure-pad file exists for this examination
  samples: Record<string, number[]>;     // t, dt, x1 y1 z1 f1, x2 y2 z2 f2, and u (under a breast: bit 1 left, bit 2 right finger) with the 3D model
  phases: Phase[]; presses: number; metrics: Metrics; tips: string[];
  dwell: number[];                       // seconds of contact per coverage cell, whole examination
  firstTouch: number[];                  // time each cell was first touched, -1 = never
  peak: number[];                        // hardest press per coverage cell, 0 = never touched
  checklist: Check[];
  coverageCurve: { t: number[]; pct: number[] };
  pressList: Press[];                    // every press in order, at its peak
  timeShift: number;                     // seconds cut from the start of the original file (for the video)
  pattern: string | null;                // search pattern label from analysis/patterns.py: strip, circular, radial, mixed
}
/** A route as x and z in mm; null where the line jumps between breasts. */
export interface RoutePath { x: (number | null)[]; z: (number | null)[] }
export interface IdealPath extends RoutePath { lengthMm: number }
export interface LearnedRoute extends RoutePath { zones: string[]; from: string[] }
export interface PlannedRoute extends RoutePath {
  method: string; coverage_pct: number | null; travel_mm: number; steps: number; minutes?: number;
  idealMm: number; efficiencyPct: number | null;
}
/** A hand-drawn route's score. map.cells: one digit per coverage cell, 0 off the breasts, 1 missed, 2 covered. */
export interface DrawnScore {
  strokes: number; coverage_pct?: number; coverage_by_breast?: Record<string, number>; travel_mm?: number; ideal_mm?: number;
  efficiency_pct?: number | null; pattern?: string; strip_order_pct?: number | null;
  dtw_ideal_mm?: number | null; dtw_model_mm?: number | null;
  map?: { x0: number; z0: number; cell: number; nx: number; nz: number; cells: string };
}
export interface Stroke { x: number[]; z: number[] }
export type BreastInput = Record<string, { centre_x: number; centre_z: number; radius: number }>;
export interface RouteModelInfo {
  trained: boolean; trained_at?: string; examinations?: string[]; moves?: number; importance?: Record<string, number>;
  cross_check?: { exact_direction: number | null; within_one_direction: number | null; baseline_repeat_last_move: number | null;
                  baseline_most_common: number | null; chance: number } | null;
  new_patients?: { patient: string; coverage_pct: number; steps: number; travel_m: number; ideal_strips_m: number; minutes: number }[];
}
export interface SkillScore { balanced_accuracy: number; auc: number | null; correct: number; tested: number }
export interface SkillCheck {
  ready: boolean; reason?: string; features: { key: string; name: string }[];
  counts: Record<string, number>; unlabelled: number; examinations?: number;
  compared?: Record<string, SkillScore>; permutation_p?: number; shuffled_mean?: number; shuffles?: number;
  weights?: { name: string; weight: number; direction: string }[];
}
export interface TranscriptCheck {
  sessions: number; side_switches: number; side_switch_median_error_s: number | null; side_switch_within_10s: number | null;
  lump_reports: number; window: string; shuffles: number;
  signals: { signal: string; at_lump_reports: number; at_random_moments: number; p_value: number }[];
}
export interface Press { t: number; start: number; end: number; x: number; y: number; z: number; peak: number; hand: number; breast: string }
export interface Mesh { vertices: [number, number, number][]; faces: [number, number, number][]; breast_region?: number[]; navel_mm: number[] }
export interface ModelOffset { offset: [number, number, number]; residual: number | null; points: number }
export interface Check { label: string; passed: boolean; detail: string }
export interface TranscriptEvent { time: number; kind: string; label: string; where: string; note: string }
export interface StyleGroup { id: number; name: string; traits: string[]; members: string[] }
export interface Styles {
  points: { id: string; x: number; y: number; group: number }[];
  groups: StyleGroup[]; leftOut: string[]; features: string[]; explained: number[]; axes?: string[];
}
export interface TimeEvent { label: string; time: number | null }

// search patterns (api/analysis/patterns.py) and similarity (api/ml/similarity.py)
export interface Heading {
  nSteps: number; pathLength: number; binEdges: number[]; rose: number[];   // rose: share of path per direction
  meanDirection: number; resultantLength: number; meanAxis: number; axialResultantLength: number;
  headFeetShare: number; acrossShare: number; reversals: number; reversalsPer100mm: number; tortuosity: number;
  radialShare?: number; tangentialShare?: number; rotationConsistency?: number;
  rotationSense?: "clockwise" | "anticlockwise" | "mixed"; meanRadius?: number;
}
export interface PatternLabel { strip: number; circular: number; radial: number; label: string; confidence: number }
export interface RegionSequence {
  nVisits: number; nRegions: number; firstVisitOrder: string[]; revisits: number;
  dwell: Record<string, number>; string: string;
}
/** One part of an examination (the whole, one breast, a third or an episode). Empty when it has no contact. */
export interface PatternPart {
  tStart: number; tEnd: number; activeTime: number; breast: string | null; breastShare: number; nPresses: number;
  meanForce: number; peakForce: number; pathLength: number; speed: number;
  heading: Heading; pattern: PatternLabel; sequence: RegionSequence; index?: number; name?: string;
}
export interface Visit { region: string; tStart: number; tEnd: number; n: number }
export interface Transitions {
  regions: string[]; counts: number[][]; probabilities: number[][]; nTransitions: number;
  transitionEntropy: number; stationaryEntropy: number; transitionEntropyNorm: number; stationaryEntropyNorm: number;
}
export interface Patterns {
  source: "contact" | "motion"; activeShare: number;
  overall: PatternPart | Record<string, never>; perBreast: Record<string, PatternPart>;
  episodes: PatternPart[]; phases: PatternPart[]; visits: Visit[]; regionString: string;
  transitions: Transitions; regionNames: Record<string, string>;   // "negZ:upper_outer" -> "RUO"
  notes: string[]; references: Record<string, string>;
}
export type View = "top" | "front" | "side";
export interface PathImages { source: string; size: number; views: Record<View, string> }   // base64 PNGs
export interface SimilarityMethod {
  description: string; distances: number[][]; clusters: Record<string, number>;
  clustering: { k: number; silhouette: number | null };
  map: Record<string, [number, number]>; nearest: Record<string, { id: string; distance: number }[]>;
}
export interface Motifs {
  nWindows: number; windowSeconds: number; k: number;
  embedding: { method: string; components?: number; explainedVariance?: number };
  clustering: { k: number; silhouette?: number | null }; sizes: number[];
  examples: { id: string; tStart: number; tEnd: number; views: Record<View, string> }[];
  timelines: Record<string, { tStart: number; tEnd: number; motif: number }[]>;
  mix: Record<string, number[]>;
}
export interface Similarity {
  ids: string[]; motifs: Motifs; methods: Record<string, SimilarityMethod>; methodNames: Record<string, string>;
  notes: string[]; references: Record<string, string>;
}
export type TableRow = Record<string, string | number | null>;
/** rows: one per examination. groups: averages; `category` is "All", "Experience" or "Mode", `group` its value, `count` how many. */
export interface TableData { rows: TableRow[]; groups: TableRow[] }

export interface FolderListing {
  path: string; parent: string | null; versions: string[]; csvCount: number;
  folders: { name: string; path: string }[];
}
export interface Status { loaded: boolean; version: string; defaultFolder: string; defaultHasData: boolean }
export interface Me { username: string; auth_required: boolean }
export interface VideoInfo { available: boolean; offset: number; file: string | null }
/** A clip in the videos folder and the examinations that use it. */
export interface VideoFile { file: string; sizeMb: number; usedBy: string[] }

/** An error with a plain message and a "what to do" hint, ready to show in the banner. */
export class ApiError extends Error {
  constructor(message: string, public hint = "", public status = 0, public path = "") { super(message); }
}

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "";
export const API_PREFIX = "/api/py";
/** Full URL of an API path such as "/dataset" (for links and <video> sources). */
export const apiUrl = (path: string) => `${API_URL}${API_PREFIX}${path}`;

const unauthorised = new Set<() => void>();
/** Called whenever a request answers 401 (not signed in, or the session expired). */
export function onUnauthorised(fn: () => void): () => void {
  unauthorised.add(fn);
  return () => { unauthorised.delete(fn); };
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  const method = init?.method ?? "GET";
  let response: Response;
  try {
    response = await fetch(apiUrl(path), { credentials: "include", ...init });
  } catch (cause) {
    throw reportError(new ApiError("The backend is not responding.",
      "Check the terminal running `npm run dev` is still open, then reload this page.", 0, path), cause);
  }
  if (response.status === 401) unauthorised.forEach((fn) => fn());
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw reportError(new ApiError(body.message ?? "Something unexpected went wrong.",
      body.hint ?? "Reload the page and try again.", response.status, `${method} ${path}`), body);
  }
  return response;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  return (await send(path, init)).json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit =>
  ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const q = (trim: boolean) => (trim ? "?trim=true" : "");
const id = encodeURIComponent;

export const api = {
  // sign-in
  me: () => call<Me>("/auth/me"),
  login: (username: string, password: string) => call<Me>("/auth/login", json("POST", { username, password })),
  logout: () => send("/auth/logout", { method: "POST" }).then(() => undefined),

  // choosing and loading data
  status: () => call<Status>("/status"),
  folders: (path?: string) => call<FolderListing>(`/folders${path ? `?path=${id(path)}` : ""}`),
  /** Open the computer's own folder window on the backend machine; null if it was cancelled. */
  chooseFolder: (start?: string) =>
    call<{ path: string | null }>(`/folders/choose${start ? `?path=${id(start)}` : ""}`, { method: "POST" }),
  /** Load a data folder (default: data/ in the repo) in one of its versions. */
  openFolder: (path: string | null, version = "raw") => call<Dataset>("/dataset/open", json("POST", { path, version })),
  /** Reload the open folder in another version. */
  changeVersion: (version: string) => call<Dataset>(`/dataset/version?version=${id(version)}`, { method: "POST" }),
  dataset: () => call<Dataset>("/dataset"),
  surface: () => call<Surface | null>("/surface"),

  // one examination
  exam: (exam: string, trim: boolean) => call<Exam>(`/exams/${id(exam)}${q(trim)}`),
  /** Pad frames as bytes: one per sensor, one frame per sample, rows then columns. */
  padFrames: async (exam: string, trim: boolean) =>
    new Uint8Array(await (await send(`/exams/${id(exam)}/pad${q(trim)}`)).arrayBuffer()),
  transcript: (exam: string, trim: boolean) => call<TranscriptEvent[]>(`/exams/${id(exam)}/transcript${q(trim)}`),
  events: (exam: string, trim: boolean) => call<TimeEvent[]>(`/exams/${id(exam)}/events${q(trim)}`),
  videoInfo: (exam: string) => call<VideoInfo>(`/exams/${id(exam)}/video/info`),
  videoUrl: (exam: string) => apiUrl(`/exams/${id(exam)}/video`),
  videos: () => call<{ folder: string; files: VideoFile[] }>("/videos"),
  /** Keep the clip (null = the current one) and offset for an examination, in data/videos.csv. */
  saveVideo: (exam: string, file: string | null, offset: number) =>
    call<VideoInfo>(`/exams/${id(exam)}/video`, json("PUT", { file, offset })),
  modelOffset: (exam: string) => call<ModelOffset>(`/exams/${id(exam)}/model-offset`),
  /** The 3D breast model, or null when scripts/make_mesh.py has not been run. */
  mesh: () => call<Mesh>("/model/mesh").catch((err: ApiError) => { if (err.status === 404) return null; throw err; }),
  patterns: (exam: string, trim: boolean) => call<Patterns>(`/exams/${id(exam)}/patterns${q(trim)}`),
  pathImages: (exam: string, trim: boolean) => call<PathImages>(`/exams/${id(exam)}/path-images${q(trim)}`),
  reportUrl: (exam: string, trim: boolean) => apiUrl(`/exams/${id(exam)}/report.pdf${q(trim)}`),
  allReportsUrl: (trim: boolean) => apiUrl(`/reports.zip${q(trim)}`),

  // every examination together
  table: (trim: boolean) => call<TableData>(`/table${q(trim)}`),
  reference: (trim: boolean) => call<Metrics | null>(`/reference${q(trim)}`),
  styles: (trim: boolean) => call<Styles>(`/analysis/styles${q(trim)}`),
  /** Motion motifs and similarity over every examination; the first call takes a second or two. */
  similarity: (trim: boolean) => call<Similarity>(`/analysis/similarity${q(trim)}`),
  idealPath: () => call<IdealPath>("/analysis/ideal-path"),
  learnedRoute: (trim: boolean) => call<LearnedRoute>(`/analysis/learned-route${q(trim)}`),
  skill: (trim: boolean) => call<SkillCheck>(`/analysis/skill${q(trim)}`),
  transcriptCheck: () => call<TranscriptCheck>("/analysis/transcript-check"),

  // route planner
  plannerStudy: () => call<BreastInput>("/planner/study"),
  routeModel: () => call<RouteModelInfo>("/planner/model"),
  trainRouteModel: () => call<RouteModelInfo>("/planner/train", { method: "POST" }),
  planRoute: (breasts: BreastInput, method: string, order: string[]) =>
    call<PlannedRoute>("/planner/plan", json("POST", { breasts, method, order })),
  scoreDrawn: (breasts: BreastInput, strokes: Stroke[]) =>
    call<DrawnScore>("/planner/score", json("POST", { breasts, strokes })),

  // trainer notes
  note: (exam: string) => call<{ text: string }>(`/notes/${id(exam)}`),
  saveNote: (exam: string, text: string) => call<{ ok: boolean }>(`/notes/${id(exam)}`, json("PUT", { text })),
};

/** null in a route means "lift the pen"; the map draws nothing across NaN. */
export function asPath(r: RoutePath): { x: number[]; z: number[] } {
  return { x: r.x.map((v) => v ?? NaN), z: r.z.map((v) => v ?? NaN) };
}
