import { useMemo } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getFingerPath, getSites } from '../lib/api.js';
import { formatDuration } from '../lib/format.js';
import { CONTACT_FORCE_N, bandColors } from '../lib/playback.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme } from '../lib/theme.js';

const Plot = createPlotlyComponent(Plotly);

/** Common top-view frame for every thumbnail so patterns compare at one scale (mm). */
export const THUMB_RANGE = { x: [-240, 240], y: [-190, 230] };

/**
 * One session's palpation pattern as a small top-view tile: faint paths of
 * both fingers, the sites in order (colour = peak band, shape = finger) and
 * the navel. Same axes for every tile.
 */
export default function PatternThumb({ sessionId, feature, isDark, onOpen, height = 230 }) {
  const paths = useAsync(() => Promise.all(['left', 'right'].map((f) => getFingerPath(sessionId, f))), [sessionId]);
  const sites = useAsync(() => getSites(sessionId, 'both').catch(() => null), [sessionId]);
  const t = chartTheme(isDark);
  const bands = bandColors(isDark);

  const data = useMemo(() => {
    if (!paths.data) return [];
    const out = paths.data.map((d, idx) => ({
      x: d.z_mm,
      y: d.x_mm,
      type: 'scatter',
      mode: 'lines',
      line: { color: t.series[idx], width: 1 },
      opacity: 0.22,
      hoverinfo: 'skip',
      showlegend: false,
    }));
    if (sites.data && sites.data.sites.length) {
      const ss = sites.data.sites;
      out.push({ x: ss.map((s) => s.z_mm), y: ss.map((s) => s.x_mm), type: 'scatter', mode: 'lines', line: { color: t.axis, width: 1, dash: 'dot' }, hoverinfo: 'skip', showlegend: false });
      out.push({
        x: ss.map((s) => s.z_mm),
        y: ss.map((s) => s.x_mm),
        customdata: ss.map((s) => [s.index, s.finger, s.peak_force_n, s.band || 'light']),
        type: 'scatter',
        mode: 'markers',
        marker: { symbol: ss.map((s) => (s.finger === 'right' ? 'square' : 'circle')), size: ss.length > 150 ? 6 : 9, color: ss.map((s) => bands[s.band] || bands.light), line: { color: t.surface, width: 0.5 } },
        hovertemplate: 'site %{customdata[0]} · %{customdata[1]}<br>%{customdata[2]:.2f} N (%{customdata[3]})<extra></extra>',
        showlegend: false,
      });
    }
    const nav = paths.data[0].navel_mm;
    out.push({ x: [nav[2]], y: [nav[0]], type: 'scatter', mode: 'markers', marker: { symbol: 'x', size: 7, color: t.muted }, hoverinfo: 'skip', showlegend: false });
    return out;
  }, [paths.data, sites.data, t, bands]);

  return (
    <section className="card thumb" onClick={() => onOpen && onOpen(sessionId)} role={onOpen ? 'button' : undefined} tabIndex={onOpen ? 0 : undefined}>
      <div className="thumb-head">
        <b>{sessionId}</b>
        {feature && (
          <span className="hint">
            {feature.experience_level !== 'unknown' ? `${feature.experience_level} · ` : ''}
            {formatDuration(feature.duration_s)} · {feature.n_sites} sites · {Math.round(feature.area_palpated_pct)} %
          </span>
        )}
      </div>
      {paths.status === 'error' ? (
        <div className="sim-pad-empty" style={{ height }}>no path</div>
      ) : (
        <Plot
          data={data}
          layout={baseLayout(isDark, {
            height,
            margin: { l: 6, r: 6, t: 4, b: 6 },
            showlegend: false,
            xaxis: { range: THUMB_RANGE.x, visible: false, fixedrange: true },
            yaxis: { range: [THUMB_RANGE.y[1], THUMB_RANGE.y[0]], visible: false, fixedrange: true, scaleanchor: 'x', scaleratio: 1 },
            hovermode: 'closest',
          })}
          config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
          useResizeHandler
          style={{ width: '100%', height }}
        />
      )}
      {sites.data && (
        <div className="thumb-foot hint">
          {sites.data.sites_per_min.toFixed(1)} sites/min · dwell {sites.data.mean_dwell_s.toFixed(1)} s{paths.data && paths.data[0].n_invalid_frames ? ` · ${paths.data[0].n_invalid_frames} noise frames removed` : ''}
        </div>
      )}
    </section>
  );
}
