import { useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getPressureSeries } from '../api.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme } from '../lib/theme.js';
import SegmentedControl from './SegmentedControl.jsx';
import StatePanel from './StatePanel.jsx';

const Plot = createPlotlyComponent(Plotly);

const SOURCES = [
  { value: 'pad_total', label: 'Pad total' },
  { value: 'finger_force_left', label: 'Left finger' },
  { value: 'finger_force_right', label: 'Right finger' },
];

export default function PressurePlot({ sessionId, isDark, hasPad }) {
  const [source, setSource] = useState(hasPad === false ? 'finger_force_right' : 'pad_total');
  const state = useAsync(() => getPressureSeries(sessionId, source), [sessionId, source]);
  const t = chartTheme(isDark);

  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Pressure vs time <span className="hint">{sessionId}</span>
        </h2>
        <SegmentedControl options={SOURCES.map((o) => (o.value === 'pad_total' && hasPad === false ? { ...o, disabled: true } : o))} value={source} onChange={setSource} label="Pressure source" />
      </div>
      <StatePanel {...state} skeletonHeight={340} unavailableText="No pressure series can be computed for this source yet." notFoundText={source === 'pad_total' ? 'This recording has no pressure pad data. Choose a finger force source.' : 'This recording has no data for this source.'}>
        {state.data && (
          <div className="plot-wrap">
            <Plot
              data={[
                {
                  x: state.data.timestamps_s,
                  y: state.data.pressure,
                  type: 'scatter',
                  mode: 'lines',
                  name: SOURCES.find((s) => s.value === state.data.source)?.label || state.data.source,
                  line: { color: t.series[0], width: 2 },
                  hovertemplate: `%{y:.2f} ${state.data.units}<extra>%{x:.2f} s</extra>`,
                },
              ]}
              layout={baseLayout(isDark, {
                height: 340,
                hovermode: 'x unified',
                showlegend: false,
                xaxis: { title: { text: 'time (s)' }, showspikes: true, spikemode: 'across', spikethickness: 1, spikecolor: t.axis, spikedash: 'solid', rangemode: 'tozero' },
                yaxis: { title: { text: `pressure (${state.data.units})` }, rangemode: 'tozero' },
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
