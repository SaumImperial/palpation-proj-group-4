import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, asPath, BreastInput, Dataset, DrawnScore, PlannedRoute, RouteModelInfo, Stroke } from "../../lib/api";
import { paintBars } from "../../lib/draw/charts";
import { downloadCsv } from "../../lib/format";
import { guard } from "../../lib/log";
import ChartCanvas from "../common/ChartCanvas";
import MapCanvas from "../common/MapCanvas";
import type { TabProps } from "./types";

const KEYS = ["negZ", "posZ"] as const;
const FIELDS = [["centre_x", "Down (mm)"], ["centre_z", "Across (mm)"], ["radius", "Radius (mm)"]] as const;
const METHODS = [["model", "Trained model"], ["ideal", "Ideal strips"], ["learned", "Zone route"], ["draw", "Draw your own"]] as const;
const COLOURS: Record<string, string> = { model: "#2e9d6b", ideal: "#1d4f91", learned: "#e07b39", draw: "#7b1fa2" };
const MIN_PEN_MM = 1;           // a new drawn point only after the mouse moves this far
const map = (b: BreastInput, f: (x: BreastInput[string], k: string) => BreastInput[string]): BreastInput =>
  Object.fromEntries(Object.entries(b).map(([k, v]) => [k, f(v, k)]));
const PRESETS: Record<string, (b: BreastInput) => BreastInput> = {
  "Study model": (b) => b,
  "Small (radius 50 mm)": (b) => map(b, (x) => ({ ...x, radius: 50 })),
  "Large (radius 90 mm)": (b) => map(b, (x) => ({ ...x, radius: 90 })),
  "Uneven sizes (60 and 80 mm)": (b) => map(b, (x, k) => ({ ...x, radius: k === "negZ" ? 60 : 80 })),
  "Wider apart (+30 mm each side)": (b) => map(b, (x) => ({ ...x, centre_z: x.centre_z + Math.sign(x.centre_z) * 30 })),
};

/** A stand-in dataset for the map: this patient's breasts and a grid around them. */
function patientScene(d: Dataset, b: BreastInput): Dataset {
  const cell = d.grid.cell, pad = d.settings.fingerRadius + cell;
  const xs = KEYS.flatMap((k) => [b[k].centre_x - b[k].radius, b[k].centre_x + b[k].radius]);
  const zs = KEYS.flatMap((k) => [b[k].centre_z - b[k].radius, b[k].centre_z + b[k].radius]);
  const x0 = Math.min(...xs) - pad, z0 = Math.min(...zs) - pad;
  return { ...d, lumps: [],
    breasts: KEYS.map((k) => ({ key: k, label: k === "negZ" ? "Right breast" : "Left breast", cx: b[k].centre_x, cz: b[k].centre_z, radius: b[k].radius })),
    grid: { ...d.grid, x0, z0, nx: Math.ceil((Math.max(...xs) + pad - x0) / cell), nz: Math.ceil((Math.max(...zs) + pad - z0) / cell) } };
}

/** The drawn route's coverage as a picture for the map: green covered, red missed. */
function coverageImage(m: NonNullable<DrawnScore["map"]>): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = m.nz; c.height = m.nx;
  const ctx = c.getContext("2d")!, img = ctx.createImageData(m.nz, m.nx);
  for (let i = 0; i < m.cells.length; i++) {
    const code = m.cells.charCodeAt(i) - 48;
    if (!code) continue;
    img.data.set(code === 2 ? [46, 157, 107, 90] : [214, 69, 65, 70], i * 4);
  }
  ctx.putImageData(img, 0, 0);
  return c;
}

/** Plan a search route for any patient's breast sizes and positions; train and check the route model. */
export default function PlannerTab({ active, dataset, surface }: TabProps) {
  const [study, setStudy] = useState<BreastInput | null>(null);
  const [preset, setPreset] = useState("Study model");
  const [breasts, setBreasts] = useState<BreastInput | null>(null);
  const [method, setMethod] = useState("model");
  const [order, setOrder] = useState("negZ,posZ");
  const [route, setRoute] = useState<PlannedRoute | null>(null);
  const [planning, setPlanning] = useState(false);
  const [model, setModel] = useState<RouteModelInfo | null>(null);
  const [training, setTraining] = useState(false);
  const [progress, setProgress] = useState(1000);
  const [playing, setPlaying] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const [strokes, setStrokes] = useState<Stroke[]>([]);
  const [pen, setPen] = useState<Stroke | null>(null);
  const [score, setScore] = useState<DrawnScore | null>(null);
  const [scoring, setScoring] = useState(false);
  const [showIdeal, setShowIdeal] = useState(true);
  const drawing = method === "draw";

  useEffect(() => {
    if (!active) return;
    let current = true;
    guard(async () => {
      const [s, m] = await Promise.all([api.plannerStudy(), api.routeModel()]);
      if (!current) return;
      setStudy(s); setModel(m);
      setBreasts((b) => b ?? s);
    });
    return () => { current = false; };
  }, [active, dataset]);

  const plan = useCallback(() => {
    if (!breasts || method === "draw") return;
    setPlanning(true); setPlaying(false);
    guard(async () => {
      try {
        setRoute(await api.planRoute(breasts, method, order.split(",")));
        setProgress(1000);
        if (method === "model" && !model?.trained) setModel(await api.routeModel());
      } finally { setPlanning(false); }
    });
  }, [breasts, method, order, model]);

  // plan again whenever the patient, method or order changes
  useEffect(() => { if (active && breasts) plan(); }, [active, breasts, method, order]);   // eslint-disable-line react-hooks/exhaustive-deps

  // drawing: the ideal strips as a guide, and a new score after every stroke or patient change
  const [guide, setGuide] = useState<PlannedRoute | null>(null);
  useEffect(() => {
    if (!active || !drawing || !breasts) return;
    let current = true;
    guard(async () => { const g = await api.planRoute(breasts, "ideal", order.split(",")); if (current) setGuide(g); });
    return () => { current = false; };
  }, [active, drawing, breasts, order]);
  useEffect(() => {
    if (!active || !drawing || !breasts) return;
    if (!strokes.length) { setScore(null); return; }
    let current = true;
    setScoring(true);
    guard(async () => {
      try { const s = await api.scoreDrawn(breasts, strokes); if (current) setScore(s); }
      finally { if (current) setScoring(false); }
    });
    return () => { current = false; };
  }, [active, drawing, breasts, strokes]);

  const penRef = useRef<Stroke | null>(null);
  const onPen = useCallback((phase: "down" | "move" | "up", at: { x: number; z: number }) => {
    const p = penRef.current;
    if (phase === "down") {
      setPlaying(false); setProgress(1000);
      penRef.current = { x: [at.x], z: [at.z] };
    } else if (!p) {
      return;
    } else if (phase === "move") {
      const n = p.x.length - 1;
      if (Math.hypot(at.x - p.x[n], at.z - p.z[n]) < MIN_PEN_MM) return;
      penRef.current = { x: [...p.x, at.x], z: [...p.z, at.z] };
    } else {
      penRef.current = null;
      setStrokes((s) => [...s, p]);
    }
    setPen(penRef.current);
  }, []);
  const drawnPath = useMemo(() => {
    const all = pen ? [...strokes, pen] : strokes;
    return all.length ? { x: all.flatMap((s, i) => (i ? [NaN, ...s.x] : s.x)), z: all.flatMap((s, i) => (i ? [NaN, ...s.z] : s.z)) } : null;
  }, [strokes, pen]);
  const coverage = useMemo(() => (drawing && score?.map ? coverageImage(score.map) : null), [drawing, score]);

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = () => {
      setProgress((p) => { const n = p >= 1000 ? 0 : Math.min(1000, p + 4); if (n >= 1000) setPlaying(false); return n; });
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  const scene = useMemo(() => (breasts ? patientScene(dataset, breasts) : dataset), [dataset, breasts]);
  const path = useMemo(() => (drawing ? drawnPath : route ? asPath(route) : null), [drawing, drawnPath, route]);
  const shown = useMemo(() => {
    if (!path) return null;
    const n = Math.max(1, Math.round((progress / 1000) * path.x.length));
    return { x: path.x.slice(0, n), z: path.z.slice(0, n) };
  }, [path, progress]);
  let last = shown ? shown.x.length - 1 : -1;
  while (shown && last > 0 && Number.isNaN(shown.x[last])) last--;
  const finger = shown && last >= 0 && !Number.isNaN(shown.x[last]) ? [{ hand: 2, x: shown.x[last], z: shown.z[last], force: 1 }] : [];

  const setField = (k: string, f: string, v: number) => {
    setPreset("custom");
    setBreasts((b) => (b ? { ...b, [k]: { ...b[k], [f]: v } } : b));
  };
  const choosePreset = (name: string) => { setPreset(name); if (study && name !== "custom") setBreasts(PRESETS[name](study)); };
  const loadFile = (f: File) => guard(async () => {
    const b = JSON.parse(await f.text()).breasts as BreastInput;
    if (!KEYS.every((k) => b?.[k] && FIELDS.every(([fd]) => typeof b[k][fd] === "number")))
      throw new Error('That file should hold {"breasts": {"negZ": {"centre_x", "centre_z", "radius"}, "posZ": {...}}} in millimetres.');
    setPreset("custom"); setBreasts(b);
  });
  const retrain = () => { setTraining(true); guard(async () => { try { setModel(await api.trainRouteModel()); if (method === "model") plan(); } finally { setTraining(false); } }); };
  const fmt = (v: number | null | undefined, d = 0, unit = "") => (v == null ? "–" : `${v.toFixed(d)}${unit}`);

  return (
    <section className="view">
      <div className="toolbar">
        <div className="seg">
          {METHODS.map(([m, label]) => <button key={m} className={m === method ? "on" : ""} onClick={() => setMethod(m)}>{label}</button>)}
        </div>
        <select value={order} onChange={(e) => setOrder(e.target.value)}>
          <option value="negZ,posZ">Right breast first</option><option value="posZ,negZ">Left breast first</option>
        </select>
        {drawing ? (
          <>
            <button onClick={() => setStrokes((s) => s.slice(0, -1))} disabled={!strokes.length}>Undo stroke</button>
            <button onClick={() => setStrokes([])} disabled={!strokes.length}>Clear</button>
            <label className="check"><input type="checkbox" checked={showIdeal} onChange={(e) => setShowIdeal(e.target.checked)} /> Show ideal strips</label>
          </>
        ) : <button className="primary" onClick={plan} disabled={planning}>{planning ? "Planning…" : "Plan route"}</button>}
        <span className="grow" />
        <button disabled={!path} onClick={() => path && downloadCsv(`route_${method}.csv`, ["step", "x_mm", "z_mm"],
          path.x.map((x, i) => [i + 1, x, path.z[i]]).filter((r) => !Number.isNaN(r[1])))}>
          Export route CSV
        </button>
      </div>
      <div className="planner-grid">
        <div className="card">
          <h3>Patient</h3>
          <p className="hint">Breast centres and sizes in millimetres, in the study&apos;s coordinates (down = towards the feet, across = to the patient&apos;s left).</p>
          <label className="stack">Start from{" "}
            <select value={preset} onChange={(e) => choosePreset(e.target.value)}>
              {Object.keys(PRESETS).map((n) => <option key={n} value={n}>{n}</option>)}
              <option value="custom">Custom</option>
            </select>
          </label>
          {breasts && (
            <div className="patient-fields">
              {KEYS.map((k) => (
                <div key={k} className="breast-fields">
                  <b>{k === "negZ" ? "Right breast" : "Left breast"}</b>
                  {FIELDS.map(([f, label]) => (
                    <label key={f}>{label}
                      <input type="number" step={1} value={Math.round(breasts[k][f])} onChange={(e) => setField(k, f, Number(e.target.value))} />
                    </label>
                  ))}
                </div>
              ))}
            </div>
          )}
          <button onClick={() => file.current?.click()}>Load geometry.json…</button>
          <input ref={file} type="file" accept=".json" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) loadFile(f); }} />
        </div>
        <div className="card planner-map">
          <div className="stat-row">
            {drawing ? (score?.strokes ? (
              <>
                <Stat label="coverage" value={fmt(score.coverage_pct, 0, "%")}
                  title={`Right breast ${fmt(score.coverage_by_breast?.negZ, 0, "%")}, left breast ${fmt(score.coverage_by_breast?.posZ, 0, "%")}`} />
                <Stat label="finger travel" value={fmt((score.travel_mm ?? 0) / 1000, 2, " m")} />
                <Stat label="efficiency" value={fmt(score.efficiency_pct, 0, "%")} title="Ideal strips length for the area covered ÷ your travel (needs 30 cm of travel)" />
                <Stat label="pattern" value={score.pattern ?? "–"} />
                <Stat label="lane order" value={fmt(score.strip_order_pct, 0, "%")} title="How closely the area was covered lane after lane" />
                <Stat label="from ideal (DTW)" value={fmt(score.dtw_ideal_mm, 1, " mm")} title="Average distance from the ideal strips after lining the paths up" />
                <Stat label="from model (DTW)" value={fmt(score.dtw_model_mm, 1, " mm")} title="Average distance from the trained model's route (– until the model is trained)" />
                {scoring && <span className="hint">Scoring…</span>}
              </>
            ) : <span className="hint">Hold the mouse button and drag across a breast to draw a route. Let go to lift the finger. Green = covered, red = missed.</span>)
            : route ? (
              <>
                <Stat label="coverage" value={fmt(route.coverage_pct, 0, "%")} />
                <Stat label="finger travel" value={fmt(route.travel_mm / 1000, 2, " m")} />
                <Stat label="ideal strips" value={fmt(route.idealMm / 1000, 2, " m")} title="Length of the ideal vertical strips for this patient" />
                <Stat label="efficiency" value={fmt(route.efficiencyPct, 0, "%")} title="Ideal strips length ÷ this route's travel" />
                <Stat label={method === "learned" ? "zones" : "steps"} value={String(route.steps)} />
                {route.minutes != null && <Stat label="estimated time" value={fmt(route.minutes, 1, " min")} title="At the examiners' average pace" />}
              </>
            ) : <span className="hint">{planning ? (method === "model" ? "Planning with the trained model (trains it first if needed)…" : "Planning…") : "Click Plan route."}</span>}
          </div>
          <MapCanvas dataset={scene} surface={preset === "Study model" ? surface : null} fingers={finger}
            heat={coverage} heatRect={coverage && score?.map ? { x0: score.map.x0, z0: score.map.z0, width: score.map.nz * score.map.cell, height: score.map.nx * score.map.cell } : null}
            onPen={drawing ? onPen : undefined}
            overlays={[
              ...(drawing && showIdeal && guide ? [{ path: asPath(guide), colour: COLOURS.ideal, width: 1, dash: [4, 4] }] : []),
              ...(shown ? [{ path: shown, colour: COLOURS[method], width: drawing ? 2.5 : method === "ideal" ? 1.6 : 2, numbered: method === "learned" }] : []),
            ]} />
          <div className="playback flat">
            <button className="play" onClick={() => setPlaying((p) => !p)} disabled={!path}>{playing ? "❚❚ Pause" : "▶ Play route"}</button>
            <input className="scrub" type="range" min={0} max={1000} value={progress} onChange={(e) => { setPlaying(false); setProgress(Number(e.target.value)); }} />
          </div>
        </div>
      </div>
      <div className="card">
        <div className="card-head">
          <h3>Route model</h3>
          <button onClick={retrain} disabled={training}>{training ? "Training… (about 15 s)" : "Retrain on loaded recordings"}</button>
        </div>
        <ModelInfo model={model} />
      </div>
    </section>
  );
}

function Stat({ label, value, title }: { label: string; value: string; title?: string }) {
  return <div className="stat" title={title}><b>{value}</b><small>{label}</small></div>;
}

function ModelInfo({ model: m }: { model: RouteModelInfo | null }) {
  const c = m?.cross_check;
  const bars = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => !c ? [] : paintBars(ctx, w, h, [
    { id: "m", label: "Model ±1 dir.", value: 100 * (c.within_one_direction ?? 0), colour: "#2e9d6b" },
    { id: "m1", label: "Model exact", value: 100 * (c.exact_direction ?? 0), colour: "#2e9d6b" },
    { id: "b1", label: "Repeat last", value: 100 * (c.baseline_repeat_last_move ?? 0), colour: "#9aa1ab" },
    { id: "b2", label: "Most common", value: 100 * (c.baseline_most_common ?? 0), colour: "#9aa1ab" },
    { id: "b3", label: "Chance exact", value: 100 * c.chance, colour: "#c4c9d0" },
    { id: "b4", label: "Chance ±1", value: 300 * c.chance, colour: "#c4c9d0" },
  ], "% of moves predicted", 0, null, null), [c]);
  if (!m?.trained) return <p className="hint">Not trained yet. It trains automatically the first time a route is planned with the trained model, or click Retrain.</p>;
  const top = Object.entries(m.importance ?? {}).slice(0, 6);
  return (
    <div className="model-grid">
      <div>
        <p>Trained {m.trained_at} on <b>{m.examinations?.length} examinations</b> ({m.moves} moves of 10 mm). Examiners with better
          coverage and efficiency count up to four times more. Saved in <code>data/model</code> (not in git).</p>
        <h4>Leave-one-examiner-out test</h4>
        <p className="hint">Each examiner is hidden in turn; the model learns from the rest and predicts which of 8 directions the
          hidden examiner moved next. ±1 = right or one direction off.</p>
        <ChartCanvas className="chart" paint={bars} />
        <h4>What the model relies on most</h4>
        <p>{top.map(([k, v]) => `${k} (${(100 * v).toFixed(0)}%)`).join(", ")}</p>
      </div>
      <div>
        <h4>Routes for new patients</h4>
        <p className="hint">The model works in breast-relative positions, so it plans for any size and placement. Fingertip and step size stay in millimetres.</p>
        <table className="metrics">
          <thead><tr>{["Patient", "Coverage", "Steps", "Travel", "Ideal strips", "Time"].map((h, i) => <th key={h} className={i ? "num" : ""}>{h}</th>)}</tr></thead>
          <tbody>
            {(m.new_patients ?? []).map((p) => (
              <tr key={p.patient}><td>{p.patient}</td><td className="num">{p.coverage_pct}%</td><td className="num">{p.steps}</td>
                <td className="num">{p.travel_m} m</td><td className="num">{p.ideal_strips_m} m</td><td className="num">{p.minutes} min</td></tr>
            ))}
          </tbody>
        </table>
        <p className="hint">All training data comes from one silicone model, so these routes are a prototype until checked on other models or patients.</p>
      </div>
    </div>
  );
}
