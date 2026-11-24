import { useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getPressureBands, getPressureSeries } from '../lib/api.js';
import { bandColors } from '../lib/playback.js';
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
  const bands = useAsync(() => getPressureBands().catch(() => null), []);
  const t = chartTheme(isDark);
  const BAND_COLORS = bandColors(isDark);
  const isForce = source !== 'pad_total';
  const yTop = state.data ? Math.max(1, ...state.data.pressure) * 1.04 : 1; // open-ended band stops at the data, not at infinity
  const bandShapes =
    isForce && bands.data && state.data
      ? bands.data.bands.map((b) => ({
          type: 'rect',
          xref: 'paper',
          x0: 0,
          x1: 1,
          yref: 'y',
          y0: b.low,
          y1: Math.min(b.high == null ? yTop : b.high, yTop),
          fillcolor: BAND_COLORS[b.band],
          opacity: 0.07,
          line: { width: 0 },
          layer: 'below',
        }))
      : [];
  const bandLabels =
    isForce && bands.data && state.data
      ? bands.data.bands.filter((b) => b.low < yTop).map((b) => ({ xref: 'paper', x: 0.995, xanchor: 'right', yref: 'y', y: b.low, yanchor: 'bottom', text: b.band, showarrow: false, font: { size: 10, color: t.muted } }))
      : [];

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
                  line: { color: state.data.source === 'finger_force_right' ? t.series[1] : state.data.source === 'finger_force_left' ? t.series[0] : t.series[2], width: 2 },
                  hovertemplate: `%{y:.2f} ${state.data.units}<extra>%{x:.2f} s</extra>`,
                },
              ]}
              layout={baseLayout(isDark, {
                height: 340,
                hovermode: 'x unified',
                showlegend: false,
                shapes: bandShapes,
                annotations: bandLabels,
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
