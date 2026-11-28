import { useEffect, useMemo, useRef, useState } from "react";
import { api, Exam, Mesh, ModelOffset } from "../../lib/api";
import { guard } from "../../lib/log";
import { Clock, useClock } from "../../lib/playback";
import { state } from "../../lib/state";
import { forceLevel, HANDS, valueAt } from "../../lib/timeline";
import Check from "../common/Check";
import ExamSelect, { keepOrFirst } from "../common/ExamSelect";
import PadPanel from "../common/PadPanel";
import PlaybackBar from "../common/PlaybackBar";
import PressurePlot from "../common/PressurePlot";
import VideoPanel from "../common/VideoPanel";
import { clockText } from "../../lib/format";
import Viewer3D, { FingerPath, frameAt, ModelGeometry, Preset, Site, toWorld, UNDER_COLOUR } from "../three/Viewer3D";
import type { TabProps } from "./types";

const RING_R = 40, RING_C = 2 * Math.PI * RING_R;
type Fingers = "both" | "1" | "2";
type ModelMode = "solid" | "glass" | "off";

/** The mesh moved by this recording's offset, in world coordinates, with the time each vertex was first palpated. */
function buildGeometry(mesh: Mesh, offset: ModelOffset, paths: FingerPath[], radius: number, contactForce: number): ModelGeometry {
  const n = mesh.vertices.length, [ox, oy, oz] = offset.offset;
  const wx = new Float32Array(n), wy = new Float32Array(n), wz = new Float32Array(n);
  mesh.vertices.forEach(([x, y, z], v) => { [wx[v], wy[v], wz[v]] = toWorld(x + ox, y + oy, z + oz); });
  const index = new Uint32Array(mesh.faces.length * 3);
  mesh.faces.forEach((f, k) => { index[3 * k] = f[0]; index[3 * k + 1] = f[2]; index[3 * k + 2] = f[1]; });

  // bucket the vertices on a grid so each press only checks its neighbours
  const buckets = new Map<string, number[]>();
  for (let v = 0; v < n; v += 1) {
    const key = `${Math.floor(wx[v] / radius)},${Math.floor(wz[v] / radius)}`;
    (buckets.get(key) ?? buckets.set(key, []).get(key)!).push(v);
  }
  const firstContact = new Float32Array(n).fill(Infinity);
  const r2 = radius * radius;
  for (const d of paths) {
    for (let i = 0; i < d.t.length; i += 1) {
      if (d.f[i] < contactForce) continue;
      const [fx, fy, fz] = toWorld(d.x[i], d.y[i], d.z[i]);
      const cx = Math.floor(fx / radius), cz = Math.floor(fz / radius);
      for (let a = -1; a <= 1; a += 1) for (let b = -1; b <= 1; b += 1) {
        for (const v of buckets.get(`${cx + a},${cz + b}`) ?? []) {
          if (firstContact[v] <= d.t[i]) continue;
          const dx = wx[v] - fx, dz = wz[v] - fz;
          if (dx * dx + dz * dz <= r2 && wy[v] >= fy - 10) firstContact[v] = d.t[i];
        }
      }
    }
  }
  const region = mesh.breast_region ?? null;
  const regionIdx: number[] = [];
  if (region) region.forEach((on, v) => { if (on) regionIdx.push(v); });
  return { wx, wy, wz, index, firstContact, region, regionIdx };
}

/** The 3D model with the finger paths, tissue dents and search pattern, plus live numbers, the video and the pressure pad. */
export default function View3DTab({ active, dataset, trim, request }: TabProps) {
  const s = dataset.settings;
  const clock = useMemo(() => new Clock(), []);
  const { position: time } = useClock(clock);
  const timeRef = useRef(0);
  timeRef.current = time;

  const [examId, setExamId] = useState(() => keepOrFirst(dataset, ""));
  const [exam, setExam] = useState<Exam | null>(null);
  const [mesh, setMesh] = useState<Mesh | null | undefined>(undefined);   // undefined = loading, null = not set up
  const [offset, setOffset] = useState<ModelOffset | null>(null);
  const [fingers, setFingers] = useState<Fingers>("both");
  const [modelMode, setModelMode] = useState<ModelMode>("solid");
  const [showPaths, setShowPaths] = useState(true);
  const [showPattern, setShowPattern] = useState(true);
  const [dent, setDent] = useState(true);
  const [paint, setPaint] = useState(true);
  const [showContacts, setShowContacts] = useState(false);
  const [showUnder, setShowUnder] = useState(true);
  const [preset, setPreset] = useState<Preset>("front");
  const [zoom, setZoom] = useState({ n: 0, factor: 1 });
  const [trail, setTrail] = useState(s.viewer.trailSeconds);

  useEffect(() => { if (request?.id) setExamId(request.id); }, [request]);
  useEffect(() => { setExamId((id) => keepOrFirst(dataset, id)); }, [dataset]);
  useEffect(() => {
    if (!active || mesh !== undefined) return;
    guard(async () => setMesh(await api.mesh()));
  }, [active, mesh]);
  useEffect(() => {
    if (!active || !examId) return;
    let current = true;
    guard(async () => {
      const [e, o] = await Promise.all([state.exam(examId), api.modelOffset(examId)]);
      if (!current) return;
      if (e !== exam) { setExam(e); clock.setSpan(e.duration); }
      setOffset(o);
    });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, examId, trim, dataset]);

  const hands: number[] = fingers === "both" ? [...HANDS] : [Number(fingers)];
  const paths: FingerPath[] = useMemo(() => {
    if (!exam) return [];
    const c = exam.samples;
    const u = c.u;    // under a breast: bit 1 = left finger, bit 2 = right finger (absent without the 3D model)
    return hands.map((h) => ({ hand: h, t: c.t, x: c[`x${h}`], y: c[`y${h}`], z: c[`z${h}`], f: c[`f${h}`],
                               under: u ? u.map((v) => (v & h) !== 0) : undefined }));
  }, [exam, fingers]);  // eslint-disable-line react-hooks/exhaustive-deps
  const colours = hands.map((h) => s.handColours[String(h)]);
  const viewerSettings = useMemo(() => ({ ...s, viewer: { ...s.viewer, trailSeconds: trail } }), [s, trail]);
  const sites: Site[] = useMemo(() => (exam?.pressList ?? []).filter((p) => hands.includes(p.hand)),
    [exam, fingers]);  // eslint-disable-line react-hooks/exhaustive-deps
  const geom = useMemo(() => (mesh && offset && paths.length
    ? buildGeometry(mesh, offset, paths, s.viewer.palpatedRadius, s.contactForce) : null), [mesh, offset, paths, s]);

  // live numbers
  const forces = exam ? hands.map((h) => Math.max(0, valueAt(exam.samples.t, exam.samples[`f${h}`], time))) : [];
  const strongest = forces.length ? Math.max(...forces) : 0;
  const level = forceLevel(strongest, s);
  let covered = 0;
  if (geom) for (const v of geom.regionIdx) if (geom.firstContact[v] <= time) covered += 1;
  const coverage = geom?.regionIdx.length ? (100 * covered) / geom.regionIdx.length : null;
  const pressesSoFar = sites.filter((p) => p.t <= time).length;
  const shares = useMemo(() => {
    const out = { light: 0, medium: 0, deep: 0 };
    if (!exam) return out;
    const c = exam.samples;
    for (let i = 0; i < c.t.length; i += 1) {
      const lvl = forceLevel(Math.max(...hands.map((h) => c[`f${h}`][i])), s);
      if (lvl !== "none") out[lvl] += c.dt[i];
    }
    return out;
  }, [exam, fingers, s]);  // eslint-disable-line react-hooks/exhaustive-deps
  const shareTotal = shares.light + shares.medium + shares.deep;
  // under the lifted breast (estimate): is a shown finger there now, and for how long so far
  const underSoFar = useMemo(() => {
    const c = exam?.samples, u = c?.u;
    if (!c || !u) return null;
    const cumulative = new Float64Array(c.t.length);
    let total = 0;
    for (let i = 0; i < c.t.length; i += 1) {
      if (hands.some((h) => (u[i] & h) !== 0)) total += c.dt[i];
      cumulative[i] = total;
    }
    return { cumulative, total };
  }, [exam, fingers]);  // eslint-disable-line react-hooks/exhaustive-deps
  const now = exam ? frameAt(exam.samples.t, time) : 0;
  const underNow = !!exam?.samples.u && hands.some((h) => (exam.samples.u[now] & h) !== 0);

  const seg = <T extends string>(value: T, set: (v: T) => void, options: [T, string, boolean?][]) => (
    <div className="seg">
      {options.map(([v, label, disabled]) => (
        <button key={v} className={value === v ? "on" : ""} disabled={disabled} onClick={() => set(v)}>{label}</button>
      ))}
    </div>
  );

  return (
    <section className="view">
      <div className="toolbar">
        <ExamSelect dataset={dataset} value={examId} onChange={setExamId} />
        <label>Camera {seg(preset, setPreset, [["front", "Front"], ["oblique", "Oblique"], ["side", "Side"]])}</label>
        <span className="seg">
          <button title="Zoom in" onClick={() => setZoom((z) => ({ n: z.n + 1, factor: 1.25 }))}>＋</button>
          <button title="Zoom out" onClick={() => setZoom((z) => ({ n: z.n + 1, factor: 0.8 }))}>－</button>
        </span>
        <label>Fingers {seg(fingers, setFingers, [["both", "Both"], ["1", "Left"], ["2", "Right"]])}</label>
        <label>Model {seg(modelMode, setModelMode, [["solid", "Solid", !mesh], ["glass", "Glass", !mesh], ["off", "Off"]])}</label>
      </div>
      <div className="toolbar layers">
        <Check label="Finger paths" checked={showPaths} onChange={setShowPaths} />
        <Check label="Search pattern (presses in order)" checked={showPattern} onChange={setShowPattern} />
        <Check label="Tissue dents" checked={dent} onChange={setDent} disabled={!mesh} />
        <Check label="Palpated tint" checked={paint} onChange={setPaint} disabled={!mesh} />
        <Check label="All contact points" checked={showContacts} onChange={setShowContacts} />
        <Check label="Under the breast (estimate)" checked={showUnder} onChange={setShowUnder} disabled={!exam?.samples.u} />
        {offset && offset.points > 0 && (
          <span className="hint" title="The model sat slightly differently in each recording; it is moved to fit this recording's firm presses.">
            Model shifted {Math.hypot(...offset.offset).toFixed(0)} mm to fit this recording
          </span>
        )}
      </div>
      <div className="body">
        <div className="pane">
          <div className="stage">
            {exam && <Viewer3D geom={geom} paths={paths} colours={colours} navel={mesh?.navel_mm ?? [174.5, 56.4, -16.4]}
              timeRef={timeRef} settings={viewerSettings} showModel={modelMode !== "off"} opacity={modelMode === "glass" ? 0.3 : 1}
              showPaths={showPaths} showContacts={showContacts} showUnder={showUnder} dent={dent} paint={paint}
              sites={showPattern ? sites : null} preset={preset} zoom={zoom} />}
            {mesh === null && (
              <p className="stage-note">The 3D breast model is not set up, so only the paths are shown. Run{" "}
                <code>scripts/make_mesh.py</code> (see data/README.md).</p>
            )}
            <div className="stage-key">
              {hands.map((h) => <span key={h}><i className={h === 2 ? "square" : "dot"} style={{ background: s.handColours[String(h)] }} />{s.handNames[String(h)]}</span>)}
              <span><i className="square" style={{ background: "#9fd3b0" }} />palpated</span>
              {showUnder && exam?.samples.u && <span><i className="dot" style={{ background: UNDER_COLOUR }} />under the breast (estimate)</span>}
              {(["light", "medium", "deep"] as const).map((l) => <span key={l}><i className="square" style={{ background: s.levelColours[l] }} />{l}</span>)}
            </div>
          </div>
          <PressurePlot exam={exam} settings={s} time={time} onSeek={(t) => clock.seek(t)} />
        </div>
        <aside>
          <h4>Live metrics</h4>
          <div className="now live">
            <div className="hero">
              <div>
                <span className="big-number">{strongest.toFixed(1)}</span> N
                <div className="hint">{strongest > s.contactForce ? "harder-pressing finger" : "not touching"}</div>
                <em className="level-chip" style={{ background: level === "none" ? "#e9edf2" : s.levelColours[level],
                  color: level === "none" ? "#5f6b7a" : level === "light" ? "#183a1f" : "#fff" }}>
                  {level === "none" ? "No contact" : `${level} pressure`}
                </em>
                {underNow && (
                  <em className="level-chip under" style={{ background: UNDER_COLOUR, color: "#fff" }}
                    title="The estimate says this finger is beneath the lifted breast (api/analysis/under.py)">
                    Under the breast
                  </em>
                )}
              </div>
              <div className="ring" title="Share of the breast surface of the 3D model within the tint radius of a press so far (display estimate; the Report uses the coverage grid)">
                <svg viewBox="0 0 92 92" width="84" height="84" aria-hidden="true">
                  <circle className="track" cx="46" cy="46" r={RING_R} />
                  <circle className="fill" cx="46" cy="46" r={RING_R} strokeDasharray={RING_C}
                    strokeDashoffset={RING_C * (1 - (coverage ?? 0) / 100)} />
                </svg>
                <span className="val">{coverage == null ? "–" : `${coverage.toFixed(0)}%`}</span>
                <span className="hint">surface palpated</span>
              </div>
            </div>
            <p>{hands.map((h, k) => (
              <span key={h} className="finger-force"><i className={h === 2 ? "square" : "dot"} style={{ background: s.handColours[String(h)] }} />
                {s.handNames[String(h)]} <b>{(forces[k] ?? 0).toFixed(2)} N</b></span>
            ))}</p>
            <p><b>Presses so far</b> {pressesSoFar} / {sites.length}</p>
            {underSoFar && underSoFar.total > 0 && (
              <p title="Estimate: the model does not bend, so check it against the video">
                <i className="dot" style={{ background: UNDER_COLOUR }} /> <b>Under the breast so far</b>{" "}
                {clockText(underSoFar.cumulative[now])} / {clockText(underSoFar.total)}
              </p>
            )}
            {shareTotal > 0 && (
              <>
                <b>Time at each pressure</b>
                <div className="share-bar">
                  {(["light", "medium", "deep"] as const).map((l) => (
                    <i key={l} style={{ width: `${(100 * shares[l]) / shareTotal}%`, background: s.levelColours[l] }}
                      title={`${l}: ${((100 * shares[l]) / shareTotal).toFixed(0)}%`} />
                  ))}
                </div>
                <div className="share-legend">
                  {(["light", "medium", "deep"] as const).map((l) => (
                    <span key={l}><i className="square" style={{ background: s.levelColours[l] }} />{l} {Math.round((100 * shares[l]) / shareTotal)}%</span>
                  ))}
                </div>
              </>
            )}
          </div>
          <VideoPanel exam={exam} clock={clock} dataset={dataset} />
          <PadPanel exam={exam} dataset={dataset} time={time} active={active} />
        </aside>
      </div>
      <PlaybackBar clock={clock} settings={s} active={active} trail={trail} onTrail={setTrail} />
    </section>
  );
}

