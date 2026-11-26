import { useMemo, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getFingerPath, getSites } from '../lib/api.js';
import { CONTACT_FORCE_N, bandColors } from '../lib/playback.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme, colorscale } from '../lib/theme.js';
import SegmentedControl from './SegmentedControl.jsx';
import StatePanel from './StatePanel.jsx';

const Plot = createPlotlyComponent(Plotly);

const FINGERS = [
  { value: 'right', label: 'Right index' },
  { value: 'left', label: 'Left index' },
];

/** Force above which a frame counts as contact (same spirit as the processing baseline). */
export { CONTACT_FORCE_N };

/**
 * Top view of the model in the trakSTAR frame: z runs across the body (plot x),
 * x runs head-to-feet (plot y, increasing downwards), matching the lab's
 * Coordinate figure. The full path is a thin neutral line; frames in contact
 * are marked and coloured by force; the navel is the fixed reference point.
 */
export default function FingerPathPlot({ sessionId, isDark, hasTracking }) {
  const [finger, setFinger] = useState('right');
  const [pattern, setPattern] = useState(true);
  const state = useAsync(() => getFingerPath(sessionId, finger), [sessionId, finger]);
  const sites = useAsync(() => getSites(sessionId, finger).catch(() => null), [sessionId, finger]);
  const t = chartTheme(isDark);
  const bands = bandColors(isDark);

  const traces = useMemo(() => {
    const d = state.data;
    if (!d) return [];
    const contact = { x: [], y: [], f: [], t: [] };
    d.force_n.forEach((f, i) => {
      if (f >= CONTACT_FORCE_N) {
        contact.x.push(d.z_mm[i]);
        contact.y.push(d.x_mm[i]);
        contact.f.push(f);
        contact.t.push(d.timestamps_s[i]);
      }
    });
    const out = [
      {
        x: d.z_mm,
        y: d.x_mm,
        customdata: d.timestamps_s,
        type: 'scatter',
        mode: 'lines',
        name: 'finger path',
        line: { color: t.axis, width: 1.5 },
        hovertemplate: 'z %{x:.0f} mm, x %{y:.0f} mm<extra>%{customdata:.1f} s</extra>',
      },
      {
        x: contact.x,
        y: contact.y,
        customdata: contact.t,
        type: 'scatter',
        mode: 'markers',
        name: `contact (≥ ${CONTACT_FORCE_N} N)`,
        marker: {
          symbol: finger === 'right' ? 'square' : 'circle',
          size: 8,
          color: contact.f,
          colorscale: colorscale(t.ramp),
          cmin: 0,
          cmax: Math.max(CONTACT_FORCE_N, ...contact.f),
          line: { color: t.surface, width: 1 },
          colorbar: {
            thickness: 10,
            len: 0.8,
            outlinewidth: 0,
            tickfont: { color: t.muted, size: 14 },
            title: { text: 'force (N)', side: 'right', font: { color: t.textSecondary, size: 14 } },
          },
        },
        hovertemplate: '%{marker.color:.2f} N<br>z %{x:.0f} mm, x %{y:.0f} mm<extra>%{customdata:.1f} s</extra>',
      },
      {
        x: [d.navel_mm[2]],
        y: [d.navel_mm[0]],
        type: 'scatter',
        mode: 'markers+text',
        name: 'navel (reference)',
        text: ['navel'],
        textposition: 'bottom center',
        textfont: { color: t.textSecondary, size: 14 },
        marker: { symbol: 'x', size: 10, color: t.textSecondary, line: { width: 1.5 } },
        hovertemplate: 'navel<br>z %{x:.1f} mm, x %{y:.1f} mm<extra></extra>',
      },
    ];
    if (pattern && sites.data && sites.data.sites.length) {
      const ss = sites.data.sites;
      const showNumbers = ss.length <= 80 ? 1 : Math.ceil(ss.length / 80);
      const numbered = ss.length <= 160; // 14 px numbers need room: hide them on very dense patterns
      out.push({
        x: ss.map((s) => s.z_mm),
        y: ss.map((s) => s.x_mm),
        type: 'scatter',
        mode: 'lines',
        name: 'search pattern (site order)',
        line: { color: t.textSecondary, width: 1.2, dash: 'dot' },
        opacity: 0.8,
        hoverinfo: 'skip',
      });
      out.push({
        x: ss.map((s) => s.z_mm),
        y: ss.map((s) => s.x_mm),
        customdata: ss.map((s) => [s.index, s.t_start, s.duration_s, s.peak_force_n, s.band || 'light']),
        text: numbered ? ss.map((s) => (s.index % showNumbers === 0 || s.index === 1 ? String(s.index) : '')) : ss.map(() => ''),
        type: 'scatter',
        mode: 'markers+text',
        name: 'palpation sites (colour = peak band)',
        textposition: 'middle center',
        textfont: { size: 14, color: ss.map((s) => (s.band === 'light' || !s.band ? '#2b1a05' : '#fff')) },
        marker: { symbol: finger === 'right' ? 'square' : 'circle', size: ss.length > 120 ? 14 : 22, color: ss.map((s) => bands[s.band] || bands.light), line: { color: t.surface, width: 1 }, opacity: 0.9 },
        hovertemplate: 'site %{customdata[0]}<br>at %{customdata[1]:.1f} s for %{customdata[2]:.1f} s<br>peak %{customdata[3]:.2f} N (%{customdata[4]})<extra></extra>',
      });
    }
    return out;
  }, [state.data, sites.data, pattern, t, finger]);

  const nContact = traces.length ? traces[1].x.length : 0;

  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Search pattern <span className="hint">top view · {state.data ? `${nContact.toLocaleString('en-GB')} contact frames` : 'trakSTAR frame, mm'}{sites.data ? ` · ${sites.data.n_sites} sites, ${sites.data.sites_per_min.toFixed(1)}/min, dwell ${sites.data.mean_dwell_s.toFixed(1)} s` : ''}{state.data && state.data.n_invalid_frames > 0 ? ` · ${state.data.n_invalid_frames} noise frames removed` : ''}</span>
        </h2>
        <div className="toolbar">
          <SegmentedControl options={[{ value: 'on', label: 'Search pattern' }, { value: 'off', label: 'Path only' }]} value={pattern ? 'on' : 'off'} onChange={(v) => setPattern(v === 'on')} label="Search pattern overlay" />
          <SegmentedControl options={FINGERS} value={finger} onChange={setFinger} label="Finger" />
        </div>
      </div>
      <StatePanel {...state} skeletonHeight={420} unavailableText="The finger path for this recording is not available yet." notFoundText={hasTracking === false ? 'This recording has no finger tracking.' : 'No path data for this finger.'}>
        {state.data && (
          <div className="plot-wrap">
            <Plot
              data={traces}
              layout={baseLayout(isDark, {
                height: 480,
                margin: { l: 56, r: 16, t: 84, b: 44 },
                showlegend: true,
                legend: { orientation: 'h', x: 0, y: 1.02, yanchor: 'bottom', font: { color: t.textSecondary, size: 14 }, bgcolor: 'rgba(0,0,0,0)' },
                hovermode: 'closest',
                xaxis: { title: { text: 'z, across the body (mm)' }, zeroline: false, constrain: 'domain' },
                yaxis: { title: { text: 'x, head to feet (mm)' }, autorange: 'reversed', zeroline: false, scaleanchor: 'x', scaleratio: 1, constrain: 'domain' },
              })}
              config={{ displayModeBar: false, responsive: true }}
              useResizeHandler
              style={{ width: '100%', height: 480 }}
            />
          </div>
        )}
      </StatePanel>
    </section>
  );
}
