/* eslint-disable @next/next/no-img-element -- trajectory images are base64 data URIs from the API */
import { useMemo, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getPathImages, getPatterns, getSimilarity } from '../lib/api.js';
import { formatDuration, formatNumber } from '../lib/format.js';
import { BREAST_LABEL, HEADING_TICKS, KIND_COLORS, KIND_LABEL, PATTERN_COLORS, PATTERN_LABEL, clusterColor, longRegion, regionColor, roseTheta, shortRegion, splitRegion } from '../lib/patterns.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme, colorscale } from '../lib/theme.js';
import FingerPathPlot from './FingerPathPlot.jsx';
import Icon from './Icons.jsx';
import StatePanel from './StatePanel.jsx';

const Plot = createPlotlyComponent(Plotly);

/**
 * Paths tab of the session page: the search pattern analysed part by part
 * (whole exam, each breast, episodes between lifts of the hand, early /
 * middle / late phases), the sequence of regions visited, the direction
 * rose, the trajectory drawn as images and the most similar sessions.
 * Every card names the published method it applies (see docs/analysis.md).
 */
export default function PathsTab({ sessionId, session, isDark, onOpenSession }) {
  const patterns = useAsync(() => getPatterns(sessionId), [sessionId]);
  const [part, setPart] = useState('overall');
  const p = patterns.data;

  const parts = useMemo(() => {
    if (!p) return [];
    const out = [{ value: 'overall', label: 'Whole exam', stats: p.overall }];
    Object.entries(p.per_breast || {}).forEach(([k, v]) => out.push({ value: `breast:${k}`, label: BREAST_LABEL[k] || k, stats: v }));
    (p.phases || []).forEach((ph) => out.push({ value: `phase:${ph.name}`, label: `${ph.name} third`, stats: ph }));
    (p.episodes || []).forEach((e) => out.push({ value: `episode:${e.index}`, label: `episode ${e.index}`, stats: e }));
    return out;
  }, [p]);
  const current = parts.find((x) => x.value === part) || parts[0];
  const stats = current ? current.stats : null;
  const hasStats = stats && stats.heading;

  return (
    <div className="review" role="tabpanel">
      <StatePanel {...patterns} skeletonHeight={120} unavailableText="The pattern analysis is not available for this recording." notFoundText={session && session.has_finger_tracking === false ? 'This recording has no finger tracking.' : 'No pattern analysis for this session.'}>
        {p && (
          <>
            <PatternHeadline p={p} stats={p.overall} />
            <section className="card">
              <div className="card-head">
                <h2>
                  Examination timeline <span className="hint">episodes between lifts of the hand, three equal phases, breast · click a bar to inspect that part</span>
                </h2>
                <PatternLegend />
              </div>
              <Timeline p={p} isDark={isDark} selected={part} onSelect={setPart} />
            </section>

            <div className="card-head" style={{ marginBottom: 0 }}>
              <h2 style={{ fontSize: 15 }}>
                Part under inspection <span className="hint">{hasStats ? `${formatDuration(stats.t_start)} – ${formatDuration(stats.t_end)} · ${stats.n_sites} sites · ${formatNumber(stats.path_length_mm / 1000, 2)} m of path` : ''}</span>
              </h2>
              <select className="session-jump" value={current ? current.value : 'overall'} onChange={(e) => setPart(e.target.value)} aria-label="Part of the examination">
                {parts.map((x) => (
                  <option key={x.value} value={x.value}>
                    {x.label}
                  </option>
                ))}
              </select>
            </div>
            {hasStats ? (
              <div className="paths-grid">
                <PatternScoresCard stats={stats} />
                <DirectionRose stats={stats} isDark={isDark} />
                <SequenceCard stats={stats} />
              </div>
            ) : (
              <div className="empty">No active frames in this part.</div>
            )}

            <div className="section-grid">
              <RegionStrip p={p} isDark={isDark} />
              <TransitionMatrix p={p} isDark={isDark} />
            </div>
          </>
        )}
      </StatePanel>

      <div className="section-grid">
        <FingerPathPlot sessionId={sessionId} isDark={isDark} hasTracking={session ? session.has_finger_tracking : undefined} />
        <TrajectoryImages sessionId={sessionId} isDark={isDark} />
      </div>

      <SimilarSessions sessionId={sessionId} isDark={isDark} onOpenSession={onOpenSession} />

      {p && (
        <section className="card">
          <div className="card-head">
            <h2>
              Methods and references <span className="hint">published techniques applied here</span>
            </h2>
          </div>
          <ul className="report-notes">
            {p.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
          <ol className="refs">
            {Object.entries(p.references).map(([k, v]) => (
              <li key={k} id={`ref-${k}`}>
                {v}
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}

function PatternLegend() {
  return (
    <div className="band-legend" aria-label="Pattern colours">
      {['strip', 'circular', 'radial', 'mixed'].map((k) => (
        <span key={k}>
          <i className="swatch" style={{ background: PATTERN_COLORS[k] }} /> {PATTERN_LABEL[k]}
        </span>
      ))}
    </div>
  );
}

function PatternHeadline({ p, stats }) {
  const h = stats && stats.heading;
  const pat = stats && stats.pattern;
  const tm = p.transitions;
  return (
    <div className="tiles">
      <Tile icon="compare" label="Dominant pattern (whole exam)" value={pat ? PATTERN_LABEL[pat.label] : '—'} unit={pat && pat.label !== 'mixed' && pat.label !== 'too short' ? `score ${formatNumber(pat[pat.label], 2)}` : ''} />
      <Tile icon="layers" label="Episodes · phases" value={`${p.episodes.length} · ${p.phases.length}`} unit="" />
      <Tile icon="grid" label="Regions visited" value={stats && stats.sequence ? `${stats.sequence.n_regions_visited} / 11` : '—'} unit={stats && stats.sequence ? `${stats.sequence.revisits} revisits` : ''} />
      <Tile icon="wave" label="Transition entropy" value={formatNumber(tm.transition_entropy_norm, 2)} unit="of 1 · lower = more systematic" />
      <Tile icon="timer" label="Speed on the model" value={h ? formatNumber(stats.speed_mm_s, 0) : '—'} unit="mm/s" />
      <Tile icon="hand" label="Local circling" value={h ? `${formatNumber(h.tortuosity, 1)}×` : '—'} unit="raw / smoothed path" />
    </div>
  );
}

function Tile({ icon, label, value, unit }) {
  return (
    <div className="tile">
      <span className="ic">
        <Icon name={icon} />
      </span>
      <div className="v">
        {value}
        {unit ? <span className="u">{unit}</span> : null}
      </div>
      <div className="k">{label}</div>
    </div>
  );
}

/** Episodes, phases and breast as horizontal time bars; one row each. Clicking selects the part. */
function Timeline({ p, isDark, selected, onSelect }) {
  const t = chartTheme(isDark);
  const rows = [];
  const bar = (row, items, color, label, value) => {
    rows.push({
      type: 'bar',
      orientation: 'h',
      y: items.map(() => row),
      x: items.map((e) => e.t_end - e.t_start),
      base: items.map((e) => e.t_start),
      marker: { color: items.map(color), line: { color: items.map((e) => (value(e) === selected ? t.text : t.surface)), width: items.map((e) => (value(e) === selected ? 2 : 1)) } },
      customdata: items.map((e) => [label(e), value(e)]),
      hovertemplate: '%{customdata[0]}<br>%{base:.0f} – %{x:.0f} s<extra></extra>',
      showlegend: false,
      width: 0.7,
    });
  };
  const episodes = p.episodes.filter((e) => e.pattern);
  bar('episodes', episodes, (e) => PATTERN_COLORS[e.pattern.label], (e) => `episode ${e.index}: ${PATTERN_LABEL[e.pattern.label]}${e.breast ? ` · ${BREAST_LABEL[e.breast]}` : ''}`, (e) => `episode:${e.index}`);
  const phases = p.phases.filter((e) => e.pattern);
  bar('phases', phases, (e) => PATTERN_COLORS[e.pattern.label], (e) => `${e.name} third: ${PATTERN_LABEL[e.pattern.label]}`, (e) => `phase:${e.name}`);
  const visits = p.visits;
  bar('regions', visits, (v) => regionColor(v.region), (v) => longRegion(v.region), () => '');
  const height = 150;
  return (
    <Plot
      data={rows}
      layout={baseLayout(isDark, {
        height,
        margin: { l: 64, r: 12, t: 4, b: 30 },
        barmode: 'overlay',
        bargap: 0.2,
        hovermode: 'closest',
        xaxis: { title: { text: 'time (s)' }, rangemode: 'tozero', zeroline: false },
        yaxis: { categoryorder: 'array', categoryarray: ['regions', 'phases', 'episodes'], showgrid: false, zeroline: false, tickfont: { size: 14, color: t.textSecondary } },
      })}
      onClick={(e) => {
        const pt = e.points && e.points[0];
        if (pt && pt.customdata && pt.customdata[1]) onSelect(pt.customdata[1]);
      }}
      config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
      useResizeHandler
      style={{ width: '100%', height }}
    />
  );
}

function PatternScoresCard({ stats }) {
  const pat = stats.pattern;
  const h = stats.heading;
  const rows = [
    { key: 'strip', hint: 'one dominant axis, back-and-forth strokes' },
    { key: 'circular', hint: 'steady circling around the breast centre' },
    { key: 'radial', hint: 'spokes in and out of the centre' },
  ];
  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Search pattern <span className="hint">{PATTERN_LABEL[pat.label]}</span>
        </h2>
      </div>
      <div className="meter-list">
        {rows.map((r) => (
          <div className="meter" key={r.key} title={r.hint}>
            <span className="name">{r.key}</span>
            <div className="track" aria-hidden="true">
              <div className="fill" style={{ width: `${Math.min(100, 100 * pat[r.key])}%`, background: PATTERN_COLORS[r.key] }} />
            </div>
            <span className="fig">{formatNumber(pat[r.key], 2)}</span>
          </div>
        ))}
      </div>
      <table className="data kv">
        <tbody>
          <tr>
            <td>Mean axis of motion</td>
            <td className="num">{formatNumber(h.mean_axis_deg, 0)}° · axial R {formatNumber(h.axial_resultant_length, 2)}</td>
          </tr>
          <tr>
            <td>Head–feet / across share</td>
            <td className="num">
              {Math.round(100 * h.head_feet_share)} % / {Math.round(100 * h.across_share)} %
            </td>
          </tr>
          <tr>
            <td>Reversals</td>
            <td className="num">{h.reversals} · {formatNumber(h.reversals_per_100mm, 1)} per 100 mm</td>
          </tr>
          {h.tangential_share != null && (
            <tr>
              <td>Tangential / radial to centre</td>
              <td className="num">
                {Math.round(100 * h.tangential_share)} % / {Math.round(100 * h.radial_share)} % · {h.rotation_sense}
              </td>
            </tr>
          )}
          <tr>
            <td>Force while pressing</td>
            <td className="num">
              {formatNumber(stats.mean_force_n, 2)} mean · {formatNumber(stats.peak_force_n, 2)} peak N
            </td>
          </tr>
        </tbody>
      </table>
      <p className="hint method">Circular statistics on the smoothed track (Fisher 1993; Berens 2009); patterns as taught for CBE (Saslow et al. 2004). Thresholds provisional.</p>
    </section>
  );
}

/** Rose of heading angles. Clockwise polar axis so the plot reads like the top view: head up, feet down, +z right. */
function DirectionRose({ stats, isDark }) {
  const t = chartTheme(isDark);
  const h = stats.heading;
  const theta = roseTheta(h.bin_edges_deg);
  const width = 360 / theta.length;
  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Direction of travel <span className="hint">share of path per heading · oriented like the top view</span>
        </h2>
      </div>
      <Plot
        data={[
          {
            type: 'barpolar',
            r: h.rose_share.map((s) => 100 * s),
            theta,
            width: theta.map(() => width),
            marker: { color: t.series[0], line: { color: t.surface, width: 1 } },
            hovertemplate: '%{r:.1f} % of path<extra></extra>',
          },
        ]}
        layout={{
          ...baseLayout(isDark, { height: 320, margin: { l: 40, r: 40, t: 44, b: 44 }, showlegend: false }),
          polar: {
            bgcolor: 'rgba(0,0,0,0)',
            angularaxis: { direction: 'clockwise', rotation: 0, tickvals: HEADING_TICKS.tickvals, ticktext: HEADING_TICKS.ticktext, tickfont: { size: 14, color: t.textSecondary }, gridcolor: t.grid, linecolor: t.axis },
            radialaxis: { showticklabels: false, gridcolor: t.grid, linecolor: 'rgba(0,0,0,0)', ticks: '' },
          },
        }}
        config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
        useResizeHandler
        style={{ width: '100%', height: 320 }}
      />
      <p className="hint method">
        Mean direction {formatNumber(h.mean_direction_deg, 0)}° (R = {formatNumber(h.resultant_length, 2)}); 16 bins on the arc-length resampled track so dwell does not count as direction.
      </p>
    </section>
  );
}

function SequenceCard({ stats }) {
  const seq = stats.sequence;
  const dwell = Object.entries(seq.dwell_s).sort((a, b) => b[1] - a[1]);
  const total = dwell.reduce((s, [, v]) => s + v, 0) || 1;
  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Sequence by area <span className="hint">{seq.n_visits} visits · {seq.revisits} revisits</span>
        </h2>
      </div>
      <div className="seq-string" aria-label="Regions in order of visit">
        {seq.string.split(' > ').map((s, i) => (
          <span key={i} className="seq-chip" style={{ borderColor: KIND_COLORS[kindOfShort(s)] }}>
            {s}
          </span>
        ))}
      </div>
      <div className="meter-list" style={{ marginTop: 10 }}>
        {dwell.slice(0, 6).map(([r, v]) => (
          <div className="meter" key={r}>
            <span className="name" title={longRegion(r)}>
              {longRegion(r)}
            </span>
            <div className="track" aria-hidden="true">
              <div className="fill" style={{ width: `${(100 * v) / total}%`, background: regionColor(r) }} />
            </div>
            <span className="fig">{formatDuration(v)}</span>
          </div>
        ))}
      </div>
      <p className="hint method">Order of first visits: {seq.first_visit_order.map(shortRegion).join(' → ') || '—'}. Region visits as a scanpath (Cristino et al. 2010).</p>
    </section>
  );
}

function kindOfShort(s) {
  if (s === 'P') return 'periphery';
  const k = s.slice(1);
  return { C: 'centre', UO: 'upper_outer', UI: 'upper_inner', LO: 'lower_outer', LI: 'lower_inner', U: 'under' }[k] || 'periphery';
}

/** Region visits over time, one row per breast plus periphery, coloured by region kind. */
function RegionStrip({ p, isDark }) {
  const t = chartTheme(isDark);
  const rowOf = (region) => {
    const { breast } = splitRegion(region);
    return breast ? BREAST_LABEL[breast] : 'periphery';
  };
  const data = [
    {
      type: 'bar',
      orientation: 'h',
      y: p.visits.map((v) => rowOf(v.region)),
      x: p.visits.map((v) => v.t_end - v.t_start),
      base: p.visits.map((v) => v.t_start),
      marker: { color: p.visits.map((v) => regionColor(v.region)), line: { width: 0 } },
      customdata: p.visits.map((v) => longRegion(v.region)),
      hovertemplate: '%{customdata}<br>%{base:.1f} – %{x:.1f} s<extra></extra>',
      showlegend: false,
      width: 0.75,
    },
  ];
  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Regions over time <span className="hint">quadrants around each breast centre · colour = region kind</span>
        </h2>
        <div className="band-legend">
          {Object.entries(KIND_LABEL).map(([k, label]) => (
            <span key={k}>
              <i className="swatch" style={{ background: KIND_COLORS[k] }} /> {label}
            </span>
          ))}
        </div>
      </div>
      <Plot
        data={data}
        layout={baseLayout(isDark, {
          height: 170,
          margin: { l: 110, r: 12, t: 4, b: 30 },
          barmode: 'overlay',
          hovermode: 'closest',
          xaxis: { title: { text: 'time (s)' }, rangemode: 'tozero', zeroline: false },
          yaxis: { categoryorder: 'array', categoryarray: ['periphery', BREAST_LABEL.neg_z, BREAST_LABEL.pos_z], showgrid: false, zeroline: false, tickfont: { size: 14, color: t.textSecondary } },
        })}
        config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
        useResizeHandler
        style={{ width: '100%', height: 170 }}
      />
      <p className="hint method">Upper = towards the head, outer = away from the midline; centre within 20 mm of the mound centroid (nipple proxy), periphery beyond 95 mm. Quadrants after Saslow et al. (2004).</p>
    </section>
  );
}

function TransitionMatrix({ p, isDark }) {
  const t = chartTheme(isDark);
  const tm = p.transitions;
  const labels = tm.regions.map(shortRegion);
  const z = tm.probabilities.map((row) => row.map((v) => (v > 0 ? v : null)));
  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Region transitions <span className="hint">{tm.n_transitions} moves · P(next | current)</span>
        </h2>
      </div>
      <Plot
        data={[
          {
            type: 'heatmap',
            z,
            x: labels,
            y: labels,
            customdata: tm.counts,
            colorscale: colorscale(t.ramp),
            zmin: 0,
            zmax: 1,
            xgap: 2,
            ygap: 2,
            showscale: false,
            hoverongaps: false,
            hovertemplate: 'from %{y} to %{x}<br>%{z:.2f} (%{customdata} moves)<extra></extra>',
          },
        ]}
        layout={baseLayout(isDark, {
          height: 300,
          margin: { l: 56, r: 8, t: 4, b: 56 },
          xaxis: { title: { text: 'to' }, tickangle: -45, showgrid: false, tickfont: { size: 14 } },
          yaxis: { title: { text: 'from' }, autorange: 'reversed', showgrid: false, tickfont: { size: 14 } },
        })}
        config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
        useResizeHandler
        style={{ width: '100%', height: 300 }}
      />
      <p className="hint method">
        Transition entropy {formatNumber(tm.transition_entropy_norm, 2)}, stationary entropy {formatNumber(tm.stationary_entropy_norm, 2)} (normalised, Krejtz et al. 2015): low = predictable, systematic order; high = scattered.
      </p>
    </section>
  );
}

/** The three orthographic trajectory images (as used for the autoencoder), magnified. */
function TrajectoryImages({ sessionId, isDark }) {
  const imgs = useAsync(() => getPathImages(sessionId, 96), [sessionId]);
  const titles = { top: 'top (z across, head up)', front: 'front (z across, y up)', side: 'side (x across, y up)' };
  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Trajectory as images <span className="hint">three views at a fixed scale · brightness = dwell (log)</span>
        </h2>
      </div>
      <StatePanel {...imgs} skeletonHeight={200} unavailableText="Images are not available.">
        {imgs.data && (
          <div className="traj-images">
            {Object.entries(imgs.data.views).map(([view, b64]) => (
              <figure key={view}>
                <img src={`data:image/png;base64,${b64}`} alt={`${view} view of the trajectory`} className={isDark ? '' : 'invert'} width={imgs.data.size} height={imgs.data.size} />
                <figcaption className="hint">{titles[view] || view}</figcaption>
              </figure>
            ))}
          </div>
        )}
      </StatePanel>
      <p className="hint method">Trajectory-to-image representation as in the previous analysis of this data (Ding 2023; Liang et al. 2021). These session images feed the shape similarity; motion motifs use 5 s windows.</p>
    </section>
  );
}

const METHOD_LABEL = { motif: 'Motion motifs', shape: 'Image shape', path: 'Path (DTW)', sequence: 'Region sequence' };

/** Nearest sessions under each distance, plus this session's motif histogram and timeline. */
function SimilarSessions({ sessionId, isDark, onOpenSession }) {
  const sim = useAsync(getSimilarity, []);
  const t = chartTheme(isDark);
  const d = sim.data;
  const k = d ? d.motifs.k : 0;
  const hist = d && d.motifs.histograms[sessionId];
  const timeline = d && d.motifs.timelines[sessionId];
  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Similar sessions <span className="hint">four distances, three nearest each · click to open</span>
        </h2>
      </div>
      <StatePanel {...sim} skeletonHeight={160} unavailableText="Cross-session analysis is not available.">
        {d && !d.methods.path && <p className="hint">At least two sessions are needed.</p>}
        {d && d.methods.path && (
          <>
            <div className="similar-grid">
              {Object.entries(d.methods).map(([m, info]) => (
                <div key={m} className="similar-col">
                  <h3>{METHOD_LABEL[m] || m}</h3>
                  <ol>
                    {(info.nearest[sessionId] || []).map((n) => (
                      <li key={n.session_id}>
                        <button type="button" className="link" onClick={() => onOpenSession && onOpenSession(n.session_id)}>
                          {n.session_id}
                        </button>
                        <span className="hint"> {formatNumber(n.distance, 2)}</span>
                      </li>
                    ))}
                  </ol>
                  <p className="hint method">{info.description}</p>
                </div>
              ))}
            </div>
            {hist && hist.length > 0 && (
              <>
                <div className="card-head" style={{ marginTop: 10 }}>
                  <h2 style={{ fontSize: 15 }}>
                    Motion motifs in this session <span className="hint">{timeline ? timeline.length : 0} windows of {d.motifs.window_s} s · {k} motif clusters over all sessions ({d.motifs.embedding.method === 'cae' ? 'convolutional autoencoder' : 'PCA'} + k-means)</span>
                  </h2>
                </div>
                <Plot
                  data={[
                    {
                      type: 'bar',
                      orientation: 'h',
                      y: timeline.map(() => 'motif'),
                      x: timeline.map((w) => w.t_end - w.t_start),
                      base: timeline.map((w) => w.t_start),
                      marker: { color: timeline.map((w) => clusterColor(w.cluster)), line: { color: t.surface, width: 1 } },
                      customdata: timeline.map((w) => w.cluster + 1),
                      hovertemplate: 'motif %{customdata}<br>%{base:.0f} – %{x:.0f} s<extra></extra>',
                      showlegend: false,
                      opacity: 0.85,
                    },
                  ]}
                  layout={baseLayout(isDark, { height: 90, margin: { l: 64, r: 12, t: 4, b: 28 }, barmode: 'overlay', xaxis: { title: { text: 'time (s)' }, rangemode: 'tozero', zeroline: false }, yaxis: { showgrid: false, zeroline: false, tickfont: { size: 14 } } })}
                  config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
                  useResizeHandler
                  style={{ width: '100%', height: 90 }}
                />
                <div className="band-legend">
                  {hist.map((share, i) => (
                    <span key={i}>
                      <i className="swatch" style={{ background: clusterColor(i) }} /> motif {i + 1}: {Math.round(100 * share)} %
                    </span>
                  ))}
                </div>
                <div className="motif-reps">
                  {d.motifs.representatives.map((r, i) =>
                    r ? (
                      <figure key={i} title={`${r.session_id} ${r.t_start}–${r.t_end} s`}>
                        <img src={`data:image/png;base64,${r.views.top}`} alt={`motif ${i + 1} representative (top view)`} className={isDark ? '' : 'invert'} style={{ borderColor: clusterColor(i) }} />
                        <figcaption className="hint">motif {i + 1}</figcaption>
                      </figure>
                    ) : null
                  )}
                </div>
                <p className="hint method">Sliding windows advance by three quarters of their length; each is drawn centred on itself in three views and embedded, following Ding (2023). k chosen by silhouette (Rousseeuw 1987). Representative = window nearest its cluster centre, top view.</p>
              </>
            )}
          </>
        )}
      </StatePanel>
    </section>
  );
}
