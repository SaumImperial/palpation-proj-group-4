import { useEffect, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getPressureSeries } from '../api.js';

const Plot = createPlotlyComponent(Plotly);

export default function PressurePlot({ sessionId, source = 'pad_total' }) {
  const [series, setSeries] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    setSeries(null);
    setError(null);
    getPressureSeries(sessionId, source)
      .then((body) => {
        if (!cancelled) setSeries(body);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId, source]);

  if (error) return <p role="alert">{error}</p>;
  if (!series) return <p>Loading {sessionId}…</p>;

  return (
    <Plot
      data={[{ x: series.timestamps_s, y: series.pressure, type: 'scatter', mode: 'lines', name: series.source }]}
      layout={{
        title: `${sessionId}: ${series.source}`,
        xaxis: { title: 'time (s)' },
        yaxis: { title: `pressure (${series.units})`, rangemode: 'tozero' },
        autosize: true,
        margin: { t: 40 },
      }}
      useResizeHandler
      style={{ width: '100%', height: '420px' }}
    />
  );
}
