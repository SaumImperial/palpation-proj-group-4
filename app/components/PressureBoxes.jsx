import { useMemo } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getFingerPath, getPressureBands } from '../lib/api.js';
import { bandColors } from '../lib/playback.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme } from '../lib/theme.js';
import StatePanel from './StatePanel.jsx';

const Plot = createPlotlyComponent(Plotly);

/**
 * Distribution of finger force over contact frames for each selected session
 * (stronger finger per frame), as box plots on a common axis with the
 * pressure bands shaded behind.
 */
export default function PressureBoxes({ sessionIds, isDark }) {
  const key = sessionIds.join(',');
  const paths = useAsync(() => Promise.all(sessionIds.map((id) => Promise.all(['left', 'right'].map((f) => getFingerPath(id, f))))), [key]);
  const bands = useAsync(() => getPressureBands().catch(() => null), []);
  const t = chartTheme(isDark);
  const bc = bandColors(isDark);

  const { data, ymax } = useMemo(() => {
    if (!paths.data) return { data: [], ymax: 1 };
    let top = 1;
    const traces = paths.data.map(([l, r], i) => {
      const contactEdge = (l.pressure_bands && l.pressure_bands[0] && l.pressure_bands[0].low) || 0.5;
      const vals = [];
      for (let k = 0; k < l.force_n.length; k += 1) {
        const f = Math.max(l.force_n[k], r.force_n[k]);
        if (f >= contactEdge) vals.push(f);
      }
      if (vals.length) top = Math.max(top, Math.min(6, Math.max(...vals)));
      return {
        type: 'box',
        name: sessionIds[i],
        y: vals,
        boxpoints: false,
        marker: { color: t.series[0] },
        line: { color: t.series[0], width: 1.5 },
        fillcolor: 'rgba(42,120,214,0.12)',
        hovertemplate: `${sessionIds[i]}<br>median %{median:.2f} N · q1 %{q1:.2f} · q3 %{q3:.2f}<extra></extra>`,
      };
    });
    return { data: traces, ymax: top * 1.05 };
  }, [paths.data, key, t]);

  const shapes =
    bands.data && bands.data.bands
      ? bands.data.bands.map((b) => ({ type: 'rect', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: b.low, y1: Math.min(b.high == null ? ymax : b.high, ymax), fillcolor: bc[b.band], opacity: 0.1, line: { width: 0 }, layer: 'below' }))
      : [];

  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Force distribution <span className="hint">contact frames, stronger finger · box = quartiles, whiskers = 1.5 IQR · bands shaded</span>
        </h2>
      </div>
      <StatePanel {...paths} skeletonHeight={260} unavailableText="Force distributions are not available.">
        {paths.data && (
          <Plot
            data={data}
            layout={baseLayout(isDark, {
              height: 280,
              margin: { l: 44, r: 12, t: 8, b: 44 },
              showlegend: false,
              shapes,
              xaxis: { showgrid: false, tickangle: sessionIds.length > 8 ? -45 : 0, tickfont: { size: 14 } },
              yaxis: { title: { text: 'N' }, range: [0, ymax], zeroline: false },
            })}
            config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
            useResizeHandler
            style={{ width: '100%', height: 280 }}
          />
        )}
      </StatePanel>
    </section>
  );
}
