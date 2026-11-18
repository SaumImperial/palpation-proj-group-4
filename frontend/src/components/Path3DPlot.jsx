import { useEffect, useMemo, useRef, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { decodePadFrames, getFingerPath, getMesh, getPadFrames, padFrameGrid } from '../api.js';
import { formatDuration } from '../lib/format.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme, colorscale } from '../lib/theme.js';
import { CONTACT_FORCE_N } from './FingerPathPlot.jsx';
import SegmentedControl from './SegmentedControl.jsx';
import StatePanel from './StatePanel.jsx';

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
const TRAIL_S = 6; // seconds of path kept behind each fingertip
const TIP_SIZE = 7;
const TIP_SIZE_CONTACT = 12;
const SKIN = { light: '#e3c9b6', dark: '#7d6659' };

/** Plotly axes: x = z (across the body), y = x (head to feet), z = y (height). */
function toPlot(d) {
  return { x: d.z_mm, y: d.x_mm, z: d.y_mm };
}

function frameAt(timestamps, t) {
  let lo = 0;
  let hi = timestamps.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (timestamps[mid] <= t) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

/**
 * 3D playback in the tracker frame: the breast model surface (aligned by an
 * estimated axis swap + offset) with each fingertip moving along its recorded
 * path. The trail and tip traces are updated imperatively with Plotly.restyle
 * so the 30k-face mesh is never re-rendered during playback.
 */
export default function Path3DPlot({ sessionId, isDark, hasTracking, hasPad }) {
  const [view, setView] = useState('both');
  const [showMesh, setShowMesh] = useState(true);
  const [showAllContacts, setShowAllContacts] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(4);
  const fingers = view === 'both' ? FINGER_ORDER : [view];
  const paths = useAsync(() => Promise.all(fingers.map((f) => getFingerPath(sessionId, f))), [sessionId, view]);
  const mesh = useAsync(() => getMesh().catch((err) => (err.status === 404 ? null : Promise.reject(err))), []);
  const pad = useAsync(
    () => (hasPad === false ? Promise.resolve(null) : getPadFrames(sessionId).then(decodePadFrames).catch((err) => (err.status === 404 ? null : Promise.reject(err)))),
    [sessionId, hasPad],
  );
  const padGdRef = useRef(null);
  const t = chartTheme(isDark);

  const gdRef = useRef(null); // Plotly graph div
  const timeRef = useRef(0); // playback time in seconds
  const rafRef = useRef(0);
  const scrubRef = useRef(null);
  const clockRef = useRef(null);
  const forceRefs = useRef({});

  const duration = paths.data ? Math.max(...paths.data.map((d) => d.timestamps_s[d.timestamps_s.length - 1])) : 0;

  // ---- static traces (React-managed) ----
  const { traces, dynamicIndex } = useMemo(() => {
    if (!paths.data) return { traces: [], dynamicIndex: {} };
    const out = [];
    if (showMesh && mesh.data) {
      const m = mesh.data;
      out.push({
        type: 'mesh3d',
        x: m.vertices.map((v) => v[2]),
        y: m.vertices.map((v) => v[0]),
        z: m.vertices.map((v) => v[1]),
        i: m.faces.map((f) => f[0]),
        j: m.faces.map((f) => f[1]),
        k: m.faces.map((f) => f[2]),
        color: isDark ? SKIN.dark : SKIN.light,
        opacity: 1,
        flatshading: false,
        lighting: { ambient: 0.75, diffuse: 0.45, specular: 0.03, roughness: 0.95, fresnel: 0.02 },
        lightposition: { x: 200, y: -600, z: 900 },
        name: 'breast model',
        showlegend: true,
        hoverinfo: 'skip',
      });
    }
    const nav = paths.data[0].navel_mm;
    out.push({
      type: 'scatter3d',
      mode: 'markers+text',
      x: [nav[2]],
      y: [nav[0]],
      z: [nav[1]],
      text: ['navel'],
      textposition: 'top center',
      textfont: { color: t.textSecondary, size: 11 },
      name: 'navel (reference)',
      marker: { symbol: 'x', size: 5, color: t.textSecondary },
      hovertemplate: 'navel<extra></extra>',
    });
    const dyn = {};
    fingers.forEach((finger, idx) => {
      const d = paths.data[idx];
      const p = toPlot(d);
      const color = t.series[FINGER_ORDER.indexOf(finger)];
      const label = finger === 'left' ? 'left index' : 'right index';
      out.push({
        type: 'scatter3d',
        mode: 'lines',
        ...p,
        name: `${label} full path`,
        line: { color, width: 1.5 },
        opacity: 0.18,
        hoverinfo: 'skip',
      });
      if (showAllContacts) {
        const c = { x: [], y: [], z: [] };
        d.force_n.forEach((f, i) => {
          if (f >= CONTACT_FORCE_N) {
            c.x.push(p.x[i]);
            c.y.push(p.y[i]);
            c.z.push(p.z[i]);
          }
        });
        out.push({ type: 'scatter3d', mode: 'markers', ...c, name: `${label} all contacts`, marker: { size: 2.5, color, opacity: 0.45 }, hoverinfo: 'skip' });
      }
      dyn[finger] = { trail: out.length, tip: out.length + 1 };
      out.push({ type: 'scatter3d', mode: 'lines', x: [], y: [], z: [], name: `${label} trail (${TRAIL_S} s)`, line: { color, width: 5 }, hoverinfo: 'skip' });
      out.push({
        type: 'scatter3d',
        mode: 'markers',
        x: [],
        y: [],
        z: [],
        name: `${label} tip`,
        marker: { size: TIP_SIZE, color, line: { color: t.surface, width: 1 } },
        hovertemplate: `${label}<extra></extra>`,
      });
    });
    return { traces: out, dynamicIndex: dyn };
  }, [paths.data, mesh.data, showMesh, showAllContacts, fingers.join(), isDark, t]);

  // ---- imperative playback ----
  const render = (time) => {
    const gd = gdRef.current;
    if (!gd || !paths.data) return;
    const update = { x: [], y: [], z: [], 'marker.size': [] };
    const indices = [];
    fingers.forEach((finger, idx) => {
      const d = paths.data[idx];
      const p = toPlot(d);
      const i = frameAt(d.timestamps_s, time);
      const i0 = frameAt(d.timestamps_s, time - TRAIL_S);
      const force = d.force_n[i];
      const ix = dynamicIndex[finger];
      if (!ix) return;
      indices.push(ix.trail, ix.tip);
      update.x.push(p.x.slice(i0, i + 1), [p.x[i]]);
      update.y.push(p.y.slice(i0, i + 1), [p.y[i]]);
      update.z.push(p.z.slice(i0, i + 1), [p.z[i]]);
      update['marker.size'].push(0, force >= CONTACT_FORCE_N ? TIP_SIZE_CONTACT : TIP_SIZE);
      const el = forceRefs.current[finger];
      if (el) el.textContent = `${force.toFixed(2)} N`;
    });
    if (indices.length) Plotly.restyle(gd, update, indices);
    if (pad.data && padGdRef.current) {
      const k = frameAt(pad.data.timestamps_s, time);
      Plotly.restyle(padGdRef.current, { z: [padFrameGrid(pad.data, k)] }, [0]);
    }
    if (clockRef.current) clockRef.current.textContent = formatDuration(time);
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
  }, [playing, speed, duration, traces]);

  useEffect(() => {
    timeRef.current = 0;
    setPlaying(false);
  }, [sessionId, view]);

  // After React hands Plotly a new trace list (toggles, new session) the dynamic
  // traces are empty again: draw the current frame on the next animation frame.
  // Never render from react-plotly's onUpdate: it fires (asynchronously) after
  // every restyle, which would loop forever.
  useEffect(() => {
    const id = requestAnimationFrame(() => render(timeRef.current));
    return () => cancelAnimationFrame(id);
  }, [traces, pad.data]);
  const seek = (value) => {
    timeRef.current = Math.min(Math.max(0, value), duration);
    render(timeRef.current);
  };

  const axis = { gridcolor: t.grid, zerolinecolor: t.axis, linecolor: t.axis, tickfont: { color: t.muted, size: 10 }, backgroundcolor: 'rgba(0,0,0,0)', showbackground: false, title: { font: { color: t.textSecondary, size: 11 } } };
  const alignment = mesh.data ? mesh.data.alignment : null;
  // Frame the model, not the stray path points far from it (margin 30 mm).
  const ranges = useMemo(() => {
    if (!mesh.data) return null;
    const lo = [Infinity, Infinity, Infinity];
    const hi = [-Infinity, -Infinity, -Infinity];
    for (const v of mesh.data.vertices) {
      for (let k = 0; k < 3; k += 1) {
        if (v[k] < lo[k]) lo[k] = v[k];
        if (v[k] > hi[k]) hi[k] = v[k];
      }
    }
    const m = 30;
    return { x: [lo[2] - m, hi[2] + m], y: [hi[0] + m, lo[0] - m], z: [Math.min(0, lo[1]) - 5, hi[1] + 60] };
  }, [mesh.data]);

  return (
    <section className="card">
      <div className="card-head">
        <h2>
          3D playback <span className="hint">{alignment ? `model aligned by ${alignment.method.split(' fitted')[0]}, median ${alignment.median_residual_mm} mm` : 'tracker frame, mm'}</span>
        </h2>
        <div className="toolbar">
          <SegmentedControl options={VIEWS} value={view} onChange={setView} label="Fingers shown" />
          <SegmentedControl
            options={[{ value: 'on', label: 'Model', disabled: mesh.data === null }, { value: 'off', label: 'Paths only' }]}
            value={showMesh && mesh.data ? 'on' : 'off'}
            onChange={(v) => setShowMesh(v === 'on')}
            label="Breast model"
          />
          <SegmentedControl options={[{ value: 'off', label: 'Hide contacts' }, { value: 'on', label: 'All contacts' }]} value={showAllContacts ? 'on' : 'off'} onChange={(v) => setShowAllContacts(v === 'on')} label="Contact frames" />
        </div>
      </div>
      <StatePanel {...paths} skeletonHeight={560} unavailableText="The 3D path for this recording is not available yet." notFoundText={hasTracking === false ? 'This recording has no finger tracking.' : 'No path data for this recording.'}>
        {paths.data && (
          <>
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
              <span className="sim-forces">
                {fingers.map((f) => (
                  <span key={f} className="sim-force">
                    <i style={{ background: t.series[FINGER_ORDER.indexOf(f)] }} />
                    {f} <b ref={(el) => { forceRefs.current[f] = el; }} className="tabular">0.00 N</b>
                  </span>
                ))}
              </span>
            </div>
            {mesh.data === null && <p className="hint" style={{ margin: '0 0 0.5rem' }}>Breast model not loaded on this backend (run scripts/make_mesh.py); showing paths only.</p>}
            <div className="sim-grid">
            <div className="plot-wrap">
              <Plot
                data={traces}
                onInitialized={(_, gd) => {
                  gdRef.current = gd;
                }}
                layout={baseLayout(isDark, {
                  height: 540,
                  margin: { l: 0, r: 0, t: 8, b: 0 },
                  showlegend: true,
                  legend: { orientation: 'h', x: 0, y: 1.0, font: { color: t.textSecondary, size: 11 }, bgcolor: 'rgba(0,0,0,0)' },
                  uirevision: sessionId,
                  scene: {
                    aspectmode: 'data',
                    xaxis: { ...axis, title: { ...axis.title, text: 'z across (mm)' }, ...(showMesh && ranges ? { range: ranges.x, autorange: false } : {}) },
                    yaxis: { ...axis, title: { ...axis.title, text: 'x head→feet (mm)' }, ...(showMesh && ranges ? { range: ranges.y, autorange: false } : { autorange: 'reversed' }) },
                    zaxis: { ...axis, title: { ...axis.title, text: 'y height (mm)' }, ...(showMesh && ranges ? { range: ranges.z, autorange: false } : {}) },
                    camera: { eye: { x: 0.15, y: -1.15, z: 0.85 }, center: { x: 0, y: 0, z: -0.15 }, up: { x: 0, y: 0, z: 1 } },
                    domain: { x: [0, 1], y: [0, 1] },
                    bgcolor: 'rgba(0,0,0,0)',
                  },
                })}
                config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
                useResizeHandler
                style={{ width: '100%', height: 540 }}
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
          </>
        )}
      </StatePanel>
    </section>
  );
}
