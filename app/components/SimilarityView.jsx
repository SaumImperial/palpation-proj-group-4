/* eslint-disable @next/next/no-img-element -- trajectory images are base64 data URIs from the API */
import { useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getSimilarity } from '../lib/api.js';
import { formatNumber } from '../lib/format.js';
import { clusterColor } from '../lib/patterns.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme, colorscale } from '../lib/theme.js';
import SegmentedControl from './SegmentedControl.jsx';
import StatePanel from './StatePanel.jsx';

const Plot = createPlotlyComponent(Plotly);

const METHODS = [
  { value: 'motif', label: 'Motion motifs' },
  { value: 'shape', label: 'Image shape' },
  { value: 'path', label: 'Path (DTW)' },
  { value: 'sequence', label: 'Region sequence' },
];

/**
 * Paths tab of the Compare page: every session placed on a similarity map
 * (classical MDS of the chosen distance), the distance matrix, and the
 * motion-motif clusters found over all sessions with each session's share.
 */
export default function SimilarityView({ isDark, onOpenSession, sessionIds }) {
  const [method, setMethod] = useState('motif');
  const sim = useAsync(getSimilarity, []);
  const t = chartTheme(isDark);
  const d = sim.data;
  const m = d && d.methods[method];
  const ids = d ? d.session_ids.filter((id) => !sessionIds || sessionIds.includes(id)) : [];
  const idx = (id) => (d ? d.session_ids.indexOf(id) : -1);

  return (
    <div role="tabpanel" className="review">
      <section className="card">
        <div className="card-head">
          <h2>
            Session similarity <span className="hint">{m ? m.description : 'computed once over every session; the first load trains the autoencoder (about 30 s)'}</span>
          </h2>
          <SegmentedControl options={METHODS} value={method} onChange={setMethod} label="Distance" />
        </div>
        <StatePanel {...sim} skeletonHeight={320} unavailableText="Cross-session analysis is not available.">
          {d && !m && <p className="hint">At least two ingested sessions are needed.</p>}
          {m && (
            <div className="section-grid">
              <div>
                <Plot
                  data={[
                    {
                      type: 'scatter',
                      mode: 'markers+text',
                      x: ids.map((id) => m.map[id][0]),
                      y: ids.map((id) => m.map[id][1]),
                      text: ids,
                      textposition: 'top center',
                      textfont: { size: 11, color: t.textSecondary },
                      marker: { size: 12, color: ids.map((id) => clusterColor(m.clusters[id])), line: { color: t.surface, width: 1 } },
                      customdata: ids.map((id) => m.clusters[id] + 1),
                      hovertemplate: '%{text}<br>cluster %{customdata}<extra></extra>',
                      showlegend: false,
                    },
                  ]}
                  layout={baseLayout(isDark, {
                    height: 360,
                    margin: { l: 24, r: 24, t: 12, b: 24 },
                    hovermode: 'closest',
                    xaxis: { showticklabels: false, zeroline: false, showgrid: true },
                    yaxis: { showticklabels: false, zeroline: false, showgrid: true, scaleanchor: 'x' },
                  })}
                  onClick={(e) => {
                    const id = e.points && e.points[0] && e.points[0].text;
                    if (id && onOpenSession) onOpenSession(id);
                  }}
                  config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
                  useResizeHandler
                  style={{ width: '100%', height: 360 }}
                />
                <p className="hint method">
                  Map: classical multidimensional scaling of the distances (Torgerson 1952); nearby sessions are similar. Colour = average-linkage cluster, k = {m.clustering.k}
                  {m.clustering.silhouette != null ? ` (silhouette ${formatNumber(m.clustering.silhouette, 2)})` : ''}. Click a session to open it.
                </p>
              </div>
              <div>
                <Plot
                  data={[
                    {
                      type: 'heatmap',
                      z: ids.map((a) => ids.map((b) => m.distances[idx(a)][idx(b)])),
                      x: ids,
                      y: ids,
                      colorscale: colorscale(t.ramp),
                      reversescale: true,
                      xgap: 1,
                      ygap: 1,
                      showscale: false,
                      hovertemplate: '%{y} vs %{x}: %{z:.2f}<extra></extra>',
                    },
                  ]}
                  layout={baseLayout(isDark, {
                    height: 360,
                    margin: { l: 56, r: 8, t: 4, b: 56 },
                    xaxis: { tickangle: -45, showgrid: false, tickfont: { size: 10 } },
                    yaxis: { autorange: 'reversed', showgrid: false, tickfont: { size: 10 } },
                  })}
                  config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
                  useResizeHandler
                  style={{ width: '100%', height: 360 }}
                />
                <p className="hint method">Distance matrix, dark = similar.</p>
              </div>
            </div>
          )}
        </StatePanel>
      </section>

      {d && d.motifs.k > 1 && (
        <section className="card">
          <div className="card-head">
            <h2>
              Motion motifs <span className="hint">{d.motifs.n_windows} windows of {d.motifs.window_s} s over all sessions → {d.motifs.k} clusters ({d.motifs.embedding.method === 'cae' ? 'convolutional autoencoder' : 'PCA eigen-images'} + k-means, silhouette {formatNumber(d.motifs.clustering.silhouette, 2)})</span>
            </h2>
          </div>
          <div className="motif-reps large">
            {d.motifs.representatives.map((r, i) =>
              r ? (
                <figure key={i}>
                  <div className="views">
                    {['top', 'front', 'side'].map((v) => (
                      <img key={v} src={`data:image/png;base64,${r.views[v]}`} alt={`motif ${i + 1} ${v} view`} className={isDark ? '' : 'invert'} style={{ borderColor: clusterColor(i) }} />
                    ))}
                  </div>
                  <figcaption className="hint">
                    <i className="swatch" style={{ background: clusterColor(i) }} /> motif {i + 1} · {d.motifs.cluster_sizes[i]} windows · e.g. {r.session_id} {r.t_start}–{r.t_end} s
                  </figcaption>
                </figure>
              ) : null
            )}
          </div>
          <Plot
            data={Array.from({ length: d.motifs.k }, (_, c) => ({
              type: 'bar',
              orientation: 'h',
              name: `motif ${c + 1}`,
              y: ids,
              x: ids.map((id) => 100 * ((d.motifs.histograms[id] || [])[c] || 0)),
              marker: { color: clusterColor(c), line: { width: 0 } },
              hovertemplate: `%{y}: %{x:.0f} % motif ${c + 1}<extra></extra>`,
            }))}
            layout={baseLayout(isDark, {
              height: Math.max(160, 22 * ids.length + 60),
              margin: { l: 56, r: 12, t: 4, b: 28 },
              barmode: 'stack',
              bargap: 0.35,
              showlegend: true,
              legend: { orientation: 'h', x: 0, y: 1.1, font: { size: 11, color: t.textSecondary } },
              xaxis: { range: [0, 100], ticksuffix: ' %', zeroline: false },
              yaxis: { autorange: 'reversed', showgrid: false, zeroline: false, tickfont: { size: 11, color: t.textSecondary } },
            })}
            onClick={(e) => {
              const id = e.points && e.points[0] && e.points[0].y;
              if (id && onOpenSession) onOpenSession(id);
            }}
            config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
            useResizeHandler
            style={{ width: '100%', height: Math.max(160, 22 * ids.length + 60) }}
          />
          <p className="hint method">
            Share of each session&apos;s windows per motif. Representative images: the window nearest each cluster centre, three views (top: z across, head up; front; side), centred on the window&apos;s own centroid at ±60 mm. Method after Ding (2023); clustering after Guo et al. (2017) lineage of CAE + k-means; k by silhouette (Rousseeuw 1987).
          </p>
          <details>
            <summary className="hint">References</summary>
            <ol className="refs">
              {Object.values(d.references).map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ol>
          </details>
        </section>
      )}
    </div>
  );
}
