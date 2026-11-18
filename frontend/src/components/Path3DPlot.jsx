import { useEffect, useMemo, useRef, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { decodePadFrames, getFingerPath, getMesh, getPadFrames, getSites, padFrameGrid } from '../api.js';
import { formatDuration } from '../lib/format.js';
import { BAND_COLORS, BAND_ORDER, CONTACT_FORCE_N, PALPATED_RADIUS_MM, bandFor, frameAt, toWorld } from '../lib/playback.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme, colorscale } from '../lib/theme.js';
import ForceTimeline from './ForceTimeline.jsx';
import SegmentedControl from './SegmentedControl.jsx';
import StatePanel from './StatePanel.jsx';
import Viewer3D from './Viewer3D.jsx';

const Plot = createPlotlyComponent(Plotly);

const VIEWS = [
  { value: 'both', label: 'Both fingers' },
  { value: 'right', label: 'Right' },
  { value: 'left', label: 'Left' },
];
const SPEEDS = [
  { value: 1, label: '1×' },
  { value: 4, label: '4×' },
  { value: 10, label: '10×' },
];
const FINGER_ORDER = ['left', 'right']; // fixed categorical order: left = series 0, right = series 1

/**
 * Playback card: data, controls, clock, force timeline and the live pad
 * panel. The 3D scene itself is Viewer3D (three.js); it reads the shared
 * clock (timeRef) every frame, so playback never re-renders React.
 */
export default function Path3DPlot({ sessionId, isDark, hasTracking, hasPad }) {
  const [view, setView] = useState('both');
  const [showMesh, setShowMesh] = useState(true);
  const [showAllContacts, setShowAllContacts] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(4);
  const [dent, setDent] = useState(true);
  const [paint, setPaint] = useState(true);
  const [translucent, setTranslucent] = useState(false);
  const [showPattern, setShowPattern] = useState(true);
  const [camera, setCamera] = useState('front');
  const [zoomReq, setZoomReq] = useState({ n: 0, factor: 1 });
  const [finalCoverage, setFinalCoverage] = useState(null);

  const fingers = view === 'both' ? FINGER_ORDER : [view];
  const paths = useAsync(() => Promise.all(fingers.map((f) => getFingerPath(sessionId, f))), [sessionId, view]);
  const sitesState = useAsync(() => getSites(sessionId, view).catch(() => null), [sessionId, view]);
  const mesh = useAsync(() => getMesh().catch((err) => (err.status === 404 ? null : Promise.reject(err))), []);
  const pad = useAsync(
    () => (hasPad === false ? Promise.resolve(null) : getPadFrames(sessionId).then(decodePadFrames).catch((err) => (err.status === 404 ? null : Promise.reject(err)))),
    [sessionId, hasPad],
  );
  const t = chartTheme(isDark); // follows the page theme

  const timeRef = useRef(0);
  const rafRef = useRef(0);
  const scrubRef = useRef(null);
  const clockRef = useRef(null);
  const forceRefs = useRef({});
  const bandRefs = useRef({});
  const timelineRef = useRef(null);
  const coverageRef = useRef(null);
  const padGdRef = useRef(null);

  const duration = paths.data ? Math.max(...paths.data.map((d) => d.timestamps_s[d.timestamps_s.length - 1])) : 0;
  const offset = (paths.data && paths.data[0].model_offset_mm) || [0, 0, 0];
  const offsetKey = offset.join(',');
  const colors = fingers.map((f) => t.series[FINGER_ORDER.indexOf(f)]);

  // ---- model geometry in world coordinates + first-contact time per vertex ----
  const geom = useMemo(() => {
    if (!mesh.data || !paths.data) return null;
    const vs = mesh.data.vertices;
    const n = vs.length;
    const wx = new Float32Array(n);
    const wy = new Float32Array(n);
    const wz = new Float32Array(n);
    for (let v = 0; v < n; v += 1) {
      const [x, y, z] = toWorld(vs[v][0] + offset[0], vs[v][1] + offset[1], vs[v][2] + offset[2]);
      wx[v] = x;
      wy[v] = y;
      wz[v] = z;
    }
    // mirrored z flips the winding: swap two indices per triangle
    const index = new Uint32Array(mesh.data.faces.length * 3);
    mesh.data.faces.forEach((f, k) => {
      index[3 * k] = f[0];
      index[3 * k + 1] = f[2];
      index[3 * k + 2] = f[1];
    });
    // first contact per vertex: spatial hash over the top view, one pass over contact frames
    const cell = PALPATED_RADIUS_MM;
    const buckets = new Map();
    for (let v = 0; v < n; v += 1) {
      const key = `${Math.floor(wx[v] / cell)},${Math.floor(wz[v] / cell)}`;
      let b = buckets.get(key);
      if (!b) buckets.set(key, (b = []));
      b.push(v);
    }
    const firstContact = new Float32Array(n).fill(Infinity);
    const r2 = cell * cell;
    paths.data.forEach((d) => {
      for (let i = 0; i < d.force_n.length; i += 1) {
        if (d.force_n[i] < CONTACT_FORCE_N) continue;
        const [fx, fy, fz] = toWorld(d.x_mm[i], d.y_mm[i], d.z_mm[i]);
        const time = d.timestamps_s[i];
        const cx = Math.floor(fx / cell);
        const cz = Math.floor(fz / cell);
        for (let a = -1; a <= 1; a += 1) {
          for (let b = -1; b <= 1; b += 1) {
            const bucket = buckets.get(`${cx + a},${cz + b}`);
            if (!bucket) continue;
            for (const v of bucket) {
              if (firstContact[v] <= time) continue;
              const dx = wx[v] - fx;
              const dz = wz[v] - fz;
              if (dx * dx + dz * dz <= r2 && wy[v] >= fy - 10) firstContact[v] = time;
            }
          }
        }
      }
    });
    const region = mesh.data.breast_region || null;
    const regionIdx = [];
    if (region) for (let v = 0; v < n; v += 1) if (region[v]) regionIdx.push(v);
    let finalCovered = 0;
    for (const v of regionIdx) if (firstContact[v] < Infinity) finalCovered += 1;
    return { wx, wy, wz, index, firstContact, region, regionIdx, finalPct: regionIdx.length ? (100 * finalCovered) / regionIdx.length : null };
  }, [mesh.data, paths.data, offsetKey]);

  useEffect(() => {
    setFinalCoverage(geom ? geom.finalPct : null);
  }, [geom]);

  // ---- per-frame DOM/pad updates (the 3D scene reads timeRef itself) ----
  const render = (time) => {
    if (!paths.data) return;
    fingers.forEach((finger, idx) => {
      const d = paths.data[idx];
      const i = frameAt(d.timestamps_s, time);
      const el = forceRefs.current[finger];
      if (el) el.textContent = `${d.force_n[i].toFixed(2)} N`;
      const bel = bandRefs.current[finger];
      if (bel) {
        const band = bandFor(d.force_n[i], d.pressure_bands);
        bel.textContent = band || 'no contact';
        bel.style.background = band ? BAND_COLORS[band] : 'transparent';
        bel.style.color = band ? (band === 'light' ? '#2b1424' : '#fff') : 'var(--muted)';
      }
    });
    if (pad.data && padGdRef.current && padGdRef.current._fullLayout) {
      const k = frameAt(pad.data.timestamps_s, time);
      Plotly.restyle(padGdRef.current, { z: [padFrameGrid(pad.data, k)] }, [0]);
    }
    if (geom && coverageRef.current && geom.regionIdx.length) {
      let covered = 0;
      for (const v of geom.regionIdx) if (geom.firstContact[v] <= time) covered += 1;
      coverageRef.current.textContent = `${((100 * covered) / geom.regionIdx.length).toFixed(0)} %`;
    }
    if (clockRef.current) clockRef.current.textContent = formatDuration(time);
    if (timelineRef.current) timelineRef.current.setTime(time);
    if (scrubRef.current && document.activeElement !== scrubRef.current) scrubRef.current.value = String(time);
  };

  useEffect(() => {
    if (!playing) return undefined;
    let last = performance.now();
    const tick = (now) => {
      timeRef.current += ((now - last) / 1000) * speed;
      last = now;
      if (timeRef.current >= duration) {
        timeRef.current = duration;
        render(timeRef.current);
        setPlaying(false);
        return;
      }
      render(timeRef.current);
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [playing, speed, duration, paths.data, pad.data, geom]);

  useEffect(() => {
    timeRef.current = 0;
    setPlaying(false);
  }, [sessionId, view]);

  useEffect(() => {
    const id = requestAnimationFrame(() => render(timeRef.current));
    return () => cancelAnimationFrame(id);
  }, [paths.data, pad.data, geom]);

  const seek = (value) => {
    timeRef.current = Math.min(Math.max(0, value), duration);
    render(timeRef.current);
  };
  const zoomBy = (factor) => setZoomReq((z) => ({ n: z.n + 1, factor }));
  const alignment = mesh.data ? mesh.data.alignment : null;

  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Palpation viewer <span className="hint">{alignment ? `model alignment estimated (median ${alignment.median_residual_mm} mm${paths.data && paths.data[0].model_offset_mm ? ', refined for this session' : ''})` : 'tracker frame, mm'}</span>
        </h2>
        <div className="toolbar">
          <SegmentedControl options={VIEWS} value={view} onChange={setView} label="Fingers shown" />
          <SegmentedControl
            options={[{ value: 'on', label: 'Model', disabled: mesh.data === null }, { value: 'glass', label: 'Translucent', disabled: mesh.data === null }, { value: 'off', label: 'Paths only' }]}
            value={!showMesh || !mesh.data ? 'off' : translucent ? 'glass' : 'on'}
            onChange={(v) => {
              setShowMesh(v !== 'off');
              setTranslucent(v === 'glass');
            }}
            label="Breast model"
          />
          <SegmentedControl options={[{ value: 'off', label: 'Hide contacts' }, { value: 'on', label: 'All contacts' }]} value={showAllContacts ? 'on' : 'off'} onChange={(v) => setShowAllContacts(v === 'on')} label="Contact frames" />
          <SegmentedControl options={[{ value: 'on', label: 'Tissue dents' }, { value: 'off', label: 'Rigid' }]} value={dent ? 'on' : 'off'} onChange={(v) => setDent(v === 'on')} label="Tissue deformation" />
          <SegmentedControl options={[{ value: 'on', label: 'Paint palpated' }, { value: 'off', label: 'Plain' }]} value={paint ? 'on' : 'off'} onChange={(v) => setPaint(v === 'on')} label="Palpated area tint" />
          <SegmentedControl options={[{ value: 'on', label: 'Search pattern' }, { value: 'off', label: 'No pattern' }]} value={showPattern ? 'on' : 'off'} onChange={(v) => setShowPattern(v === 'on')} label="Search pattern" />
          <SegmentedControl options={[{ value: 'front', label: 'Front' }, { value: 'oblique', label: 'Oblique' }, { value: 'side', label: 'Side' }]} value={camera} onChange={setCamera} label="Camera" />
          <span className="zoom-group" role="group" aria-label="Zoom">
            <button type="button" className="btn small" onClick={() => zoomBy(1.25)} aria-label="Zoom in">+</button>
            <button type="button" className="btn small" onClick={() => zoomBy(0.8)} aria-label="Zoom out">−</button>
            <button type="button" className="btn small" onClick={() => setCamera((c) => c)} aria-label="Reset view" title="Pick a camera preset to reset the view">Fit</button>
          </span>
        </div>
      </div>
      <StatePanel {...paths} skeletonHeight={560} unavailableText="The 3D path for this recording is not available yet." notFoundText={hasTracking === false ? 'This recording has no finger tracking.' : 'No path data for this recording.'}>
        {paths.data && (
          <div className="viewer">
            <div className="sim-bar">
              <button type="button" className="btn primary small" onClick={() => setPlaying((p) => !p)} aria-label={playing ? 'Pause' : 'Play'}>
                {playing ? '❚❚ Pause' : '▶ Play'}
              </button>
              <button type="button" className="btn small" onClick={() => { setPlaying(false); seek(0); }} aria-label="Restart">
                ↺
              </button>
              <input ref={scrubRef} className="scrub" type="range" min="0" max={duration} step="0.05" defaultValue="0" aria-label="Playback position" onInput={(e) => seek(Number(e.target.value))} />
              <span className="sim-clock tabular">
                <span ref={clockRef}>0:00</span> / {formatDuration(duration)}
              </span>
              <SegmentedControl options={SPEEDS} value={speed} onChange={setSpeed} label="Playback speed" />
              <span className="sim-coverage" title="Share of the breast-mound surface (geometric estimate from the model) within 12 mm of a press so far">
                {sitesState.data && <span className="hint">{sitesState.data.n_sites} sites · </span>}palpated <b ref={coverageRef} className="tabular">0 %</b>
                {finalCoverage !== null && <span className="hint"> of {finalCoverage.toFixed(0)} % by the end</span>}
              </span>
              <span className="sim-forces">
                {fingers.map((f) => (
                  <span key={f} className="sim-force">
                    <i style={{ background: t.series[FINGER_ORDER.indexOf(f)] }} />
                    {f} <b ref={(el) => { forceRefs.current[f] = el; }} className="tabular">0.00 N</b>
                    <em ref={(el) => { bandRefs.current[f] = el; }} className="band-chip">no contact</em>
                  </span>
                ))}
              </span>
            </div>
            <div className="band-legend" aria-label="Pressure bands">
              {BAND_ORDER.map((b) => {
                const def = paths.data[0].pressure_bands.find((x) => x.band === b);
                return (
                  <span key={b} className="band-key">
                    <i style={{ background: BAND_COLORS[b] }} />
                    {b}
                    {def && <span className="hint"> {def.high == null ? `≥ ${def.low} N` : `${def.low}–${def.high} N`}</span>}
                  </span>
                );
              })}
              <span className="hint">provisional edges</span>
            </div>
            <ForceTimeline ref={timelineRef} series={paths.data} duration={duration} colors={colors} isDark={isDark} bands={paths.data[0].pressure_bands} onSeek={(v) => { setPlaying(false); seek(v); }} />
            {mesh.data === null && <p className="hint" style={{ margin: '0 0 0.5rem' }}>Breast model not loaded on this backend (run scripts/make_mesh.py); showing paths only.</p>}
            <div className="sim-grid">
              <div className="viewer-canvas">
                <Viewer3D
                  geom={geom}
                  paths={paths.data}
                  colors={colors}
                  navel={paths.data[0].navel_mm}
                  timeRef={timeRef}
                  showMesh={showMesh}
                  dent={dent}
                  paint={paint}
                  showContacts={showAllContacts}
                  preset={camera}
                  zoomReq={zoomReq}
                  opacity={translucent ? 0.28 : 1}
                  isDark={isDark}
                  sites={showPattern && sitesState.data ? sitesState.data.sites : null}
                />
              </div>
              <div className="sim-pad">
                <h3>
                  Pressure pad <span className="hint">{pad.data ? 'live, rise above resting level' : hasPad === false ? 'no pad in this recording' : pad.loading ? 'loading…' : 'not available'}</span>
                </h3>
                {pad.data ? (
                  <Plot
                    data={[
                      {
                        z: padFrameGrid(pad.data, 0),
                        type: 'heatmap',
                        colorscale: colorscale(t.ramp),
                        zmin: 0,
                        zmax: pad.data.vmax,
                        zsmooth: 'best',
                        showscale: false,
                        hovertemplate: `row %{y}, col %{x}<br>%{z:.4f} ${pad.data.units}<extra></extra>`,
                      },
                    ]}
                    onInitialized={(_, gd) => {
                      padGdRef.current = gd;
                    }}
                    onPurge={() => {
                      padGdRef.current = null;
                    }}
                    layout={baseLayout(isDark, {
                      height: 300,
                      margin: { l: 28, r: 8, t: 8, b: 28 },
                      xaxis: { showgrid: false, zeroline: false, constrain: 'domain', tickfont: { size: 9 } },
                      yaxis: { showgrid: false, zeroline: false, autorange: 'reversed', scaleanchor: 'x', scaleratio: 1, constrain: 'domain', tickfont: { size: 9 } },
                    })}
                    config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
                    useResizeHandler
                    style={{ width: '100%', height: 300 }}
                  />
                ) : (
                  <div className="sim-pad-empty">{hasPad === false ? 'This recording was made before the pad was added.' : 'Pad frames are not available for this session.'}</div>
                )}
                <p className="hint">The pad grid is 44 × 52 sensors; its placement on the model is not yet known, so it is shown flat.</p>
              </div>
            </div>
          </div>
        )}
      </StatePanel>
    </section>
  );
}
