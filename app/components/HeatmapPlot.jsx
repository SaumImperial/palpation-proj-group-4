import { useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getHeatmap } from '../lib/api.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme, colorscale } from '../lib/theme.js';
import SegmentedControl from './SegmentedControl.jsx';
import StatePanel from './StatePanel.jsx';

const Plot = createPlotlyComponent(Plotly);

const KINDS = [
  { value: 'coverage', label: 'Coverage' },
  { value: 'mean_pressure', label: 'Mean pressure' },
  { value: 'peak_pressure', label: 'Peak pressure' },
];

export default function HeatmapPlot({ sessionId, isDark, hasPad }) {
  const [kind, setKind] = useState('coverage');
  const state = useAsync(() => getHeatmap(sessionId, kind), [sessionId, kind]);
  const t = chartTheme(isDark);

  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Pressure pad <span className="hint">{hasPad === false ? 'no pad in this recording' : '44 × 52 sensors'}</span>
        </h2>
        <SegmentedControl options={KINDS} value={kind} onChange={setKind} label="Heatmap kind" />
      </div>
      <StatePanel {...state} skeletonHeight={340} unavailableText="The contact mask and pressure map for this recording are not computed yet." notFoundText="This recording was made before the pressure pad was added, so there is no sensor grid to show.">
        {state.data && (
          <div className="plot-wrap">
            <Plot
              data={[
                {
                  z: state.data.values,
                  type: 'heatmap',
                  colorscale: colorscale(t.ramp),
                  zmin: 0,
                  xgap: 1,
                  ygap: 1,
                  hovertemplate: `row %{y}, col %{x}<br>%{z:.3f} ${state.data.units}<extra></extra>`,
                  colorbar: {
                    thickness: 10,
                    len: 0.9,
                    outlinewidth: 0,
                    tickfont: { color: t.muted, size: 10 },
                    title: { text: state.data.units, side: 'right', font: { color: t.textSecondary, size: 11 } },
                  },
                },
              ]}
              layout={baseLayout(isDark, {
                height: 340,
                margin: { l: 40, r: 10, t: 8, b: 36 },
                xaxis: { title: { text: 'column' }, showgrid: false, zeroline: false, constrain: 'domain' },
                yaxis: { title: { text: 'row' }, showgrid: false, zeroline: false, autorange: 'reversed', scaleanchor: 'x', scaleratio: 1, constrain: 'domain' },
              })}
              config={{ displayModeBar: false, responsive: true }}
              useResizeHandler
              style={{ width: '100%', height: 340 }}
            />
          </div>
        )}
      </StatePanel>
    </section>
  );
}
