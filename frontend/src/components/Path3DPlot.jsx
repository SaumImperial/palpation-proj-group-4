import { useMemo, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getFingerPath, getMesh } from '../api.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme } from '../lib/theme.js';
import { CONTACT_FORCE_N } from './FingerPathPlot.jsx';
import SegmentedControl from './SegmentedControl.jsx';
import StatePanel from './StatePanel.jsx';

const Plot = createPlotlyComponent(Plotly);

const VIEWS = [
  { value: 'both', label: 'Both fingers' },
  { value: 'right', label: 'Right' },
  { value: 'left', label: 'Left' },
];

const FINGER_ORDER = ['left', 'right']; // fixed categorical order: left = series 0, right = series 1

/** Plotly axes: x = z (across the body), y = x (head to feet), z = y (height). */
function toPlot(d) {
  return { x: d.z_mm, y: d.x_mm, z: d.y_mm };
}

/**
 * 3D view in the tracker frame: the breast model surface (aligned to the
 * tracker by an estimated axis swap + offset) with each finger's path and
 * its contact frames. Identity is colour by finger; force is in the hover.
 */
export default function Path3DPlot({ sessionId, isDark, hasTracking }) {
  const [view, setView] = useState('both');
  const [showMesh, setShowMesh] = useState(true);
  const fingers = view === 'both' ? FINGER_ORDER : [view];
  const paths = useAsync(() => Promise.all(fingers.map((f) => getFingerPath(sessionId, f))), [sessionId, view]);
  const mesh = useAsync(() => getMesh().catch((err) => (err.status === 404 ? null : Promise.reject(err))), []);
  const t = chartTheme(isDark);

  const traces = useMemo(() => {
    if (!paths.data) return [];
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
        color: isDark ? '#2c2c2a' : '#e1e0d9',
        opacity: 0.85,
        flatshading: false,
        lighting: { ambient: 0.65, diffuse: 0.6, specular: 0.05, roughness: 0.9, fresnel: 0.1 },
        lightposition: { x: 0, y: -400, z: 800 },
        name: 'breast model',
        showlegend: true,
        hoverinfo: 'skip',
      });
    }
    fingers.forEach((finger, idx) => {
      const d = paths.data[idx];
      const p = toPlot(d);
      const color = t.series[FINGER_ORDER.indexOf(finger)];
      const label = finger === 'left' ? 'left index' : 'right index';
      out.push({
        type: 'scatter3d',
        mode: 'lines',
        ...p,
        customdata: d.timestamps_s,
        name: `${label} path`,
        line: { color, width: 2 },
        opacity: 0.55,
        hovertemplate: `${label}<br>%{customdata:.1f} s<extra></extra>`,
      });
      const c = { x: [], y: [], z: [], f: [], t: [] };
      d.force_n.forEach((f, i) => {
        if (f >= CONTACT_FORCE_N) {
          c.x.push(p.x[i]);
          c.y.push(p.y[i]);
          c.z.push(p.z[i]);
          c.f.push(f);
          c.t.push(d.timestamps_s[i]);
        }
      });
      out.push({
        type: 'scatter3d',
        mode: 'markers',
        x: c.x,
        y: c.y,
        z: c.z,
        customdata: c.f.map((f, i) => [f, c.t[i]]),
        name: `${label} contact`,
        marker: { size: 3, color, opacity: 0.9 },
        hovertemplate: `${label}<br>%{customdata[0]:.2f} N at %{customdata[1]:.1f} s<extra></extra>`,
      });
    });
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
    return out;
  }, [paths.data, mesh.data, showMesh, fingers.join(), isDark, t]);

  const axis = { gridcolor: t.grid, zerolinecolor: t.axis, linecolor: t.axis, tickfont: { color: t.muted, size: 10 }, backgroundcolor: 'rgba(0,0,0,0)', showbackground: false, title: { font: { color: t.textSecondary, size: 11 } } };
  const alignment = mesh.data ? mesh.data.alignment : null;

  return (
    <section className="card">
      <div className="card-head">
        <h2>
          3D view <span className="hint">{alignment ? `model aligned by ${alignment.method.split(' fitted')[0]}, median ${alignment.median_residual_mm} mm` : 'tracker frame, mm'}</span>
        </h2>
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <SegmentedControl options={VIEWS} value={view} onChange={setView} label="Fingers shown" />
          <SegmentedControl
            options={[{ value: 'on', label: 'Model', disabled: mesh.data === null }, { value: 'off', label: 'Paths only' }]}
            value={showMesh && mesh.data ? 'on' : 'off'}
            onChange={(v) => setShowMesh(v === 'on')}
            label="Breast model"
          />
        </div>
      </div>
      <StatePanel {...paths} skeletonHeight={520} unavailableText="The 3D path for this recording is not available yet." notFoundText={hasTracking === false ? 'This recording has no finger tracking.' : 'No path data for this recording.'}>
        {paths.data && (
          <div className="plot-wrap">
            {mesh.data === null && <p className="hint" style={{ margin: '0 0 0.5rem' }}>Breast model not loaded on this backend (run scripts/make_mesh.py); showing paths only.</p>}
            <Plot
              data={traces}
              layout={baseLayout(isDark, {
                height: 520,
                margin: { l: 0, r: 0, t: 8, b: 0 },
                showlegend: true,
                legend: { orientation: 'h', x: 0, y: 1.0, font: { color: t.textSecondary, size: 11 }, bgcolor: 'rgba(0,0,0,0)' },
                scene: {
                  aspectmode: 'data',
                  xaxis: { ...axis, title: { ...axis.title, text: 'z across (mm)' } },
                  yaxis: { ...axis, title: { ...axis.title, text: 'x head→feet (mm)' }, autorange: 'reversed' },
                  zaxis: { ...axis, title: { ...axis.title, text: 'y height (mm)' } },
                  camera: { eye: { x: 0.1, y: -0.95, z: 0.7 }, center: { x: 0, y: 0, z: -0.1 }, up: { x: 0, y: 0, z: 1 } },
                  domain: { x: [0, 1], y: [0, 1] },
                  bgcolor: 'rgba(0,0,0,0)',
                },
              })}
              config={{ displayModeBar: false, responsive: true }}
              useResizeHandler
              style={{ width: '100%', height: 520 }}
            />
          </div>
        )}
      </StatePanel>
    </section>
  );
}
