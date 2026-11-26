import { useMemo, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getFeatures, getGroups } from '../lib/api.js';
import { formatDuration, formatNumber, humanise } from '../lib/format.js';
import { useAsync } from '../lib/useAsync.js';
import { BAND_ORDER, bandColors } from '../lib/playback.js';
import { baseLayout, chartTheme } from '../lib/theme.js';
import PatternThumb from './PatternThumb.jsx';
import PressureBoxes from './PressureBoxes.jsx';
import SegmentedControl from './SegmentedControl.jsx';
import SimilarityView from './SimilarityView.jsx';
import StatePanel from './StatePanel.jsx';
import Tabs from './Tabs.jsx';

const TABS = [
  { value: 'features', label: 'Features', hint: 'per session & by group' },
  { value: 'pressure', label: 'Pressure', hint: 'force distributions' },
  { value: 'paths', label: 'Paths', hint: 'similarity & motifs' },
];

const Plot = createPlotlyComponent(Plotly);

const GROUP_BY = [
  { value: 'experience_level', label: 'Experience level' },
  { value: 'role', label: 'Role' },
  { value: 'has_pressure_pad', label: 'Pressure pad' },
];

/** Features shown as charts and table columns: key, label, unit, formatter. */
const FEATURES = [
  { key: 'area_palpated_pct', label: 'Area palpated', unit: '%', fmt: (v) => formatNumber(v, 0) },
  { key: 'mean_pressure', label: 'Mean pressure', unit: 'N', fmt: (v) => formatNumber(v, 2) },
  { key: 'median_pressure', label: 'Median pressure', unit: 'N', fmt: (v) => formatNumber(v, 2) },
  { key: 'p90_pressure', label: '90th percentile pressure', unit: 'N', fmt: (v) => formatNumber(v, 2) },
  { key: 'peak_pressure', label: 'Peak pressure', unit: 'N', fmt: (v) => formatNumber(v, 2) },
  { key: 'std_pressure', label: 'Pressure spread (sd)', unit: 'N', fmt: (v) => formatNumber(v, 2) },
  { key: 'contact_share', label: 'Time in contact', unit: '', fmt: (v) => `${formatNumber(100 * v, 0)} %`, scale: 100, chartUnit: '%' },
  { key: 'impulse_ns', label: 'Impulse', unit: 'N·s', fmt: (v) => formatNumber(v, 0) },
  { key: 'left_mean_pressure', label: 'Left mean pressure', unit: 'N', fmt: (v) => formatNumber(v, 2) },
  { key: 'right_mean_pressure', label: 'Right mean pressure', unit: 'N', fmt: (v) => formatNumber(v, 2) },
  { key: 'deep_frac', label: 'Share of contact at deep pressure', unit: '', fmt: (v) => `${formatNumber(100 * v, 0)} %`, scale: 100, chartUnit: '%' },
  { key: 'sites_per_min', label: 'Palpation sites per minute', unit: '/min', fmt: (v) => formatNumber(v, 1) },
  { key: 'mean_dwell_s', label: 'Mean dwell per site', unit: 's', fmt: (v) => formatNumber(v, 1) },
  { key: 'duration_s', label: 'Duration', unit: 'min', fmt: (v) => formatDuration(v), scale: 1 / 60, chartUnit: 'min' },
  { key: 'n_sites', label: 'Palpation sites', unit: '', fmt: (v) => formatNumber(v, 0) },
];

function groupOf(row, by) {
  const v = row[by];
  return by === 'has_pressure_pad' ? (v ? 'pad' : 'no pad') : String(v);
}

/** Deterministic horizontal jitter inside a group column (hash of the id). */
function jitter(id) {
  let h = 0;
  for (let i = 0; i < id.length; i += 1) h = (h * 31 + id.charCodeAt(i)) >>> 0;
  return ((h % 1000) / 1000 - 0.5) * 0.5;
}

const BAR_FEATURES = ['area_palpated_pct', 'mean_pressure', 'median_pressure', 'peak_pressure', 'contact_share', 'sites_per_min', 'mean_dwell_s', 'impulse_ns'];

export default function CompareView({ isDark, onOpenSession }) {
  const [by, setBy] = useState('experience_level');
  const [selected, setSelected] = useState(null); // null = all sessions
  const [sortKey, setSortKey] = useState('session_id');
  const [tab, setTab] = useState('features');
  const features = useAsync(getFeatures, []);
  const groups = useAsync(() => getGroups(by), [by]);
  const t = chartTheme(isDark);
  const bands = bandColors(isDark);

  const allIds = useMemo(() => (features.data ? features.data.features.map((r) => r.session_id) : []), [features.data]);
  const chosen = useMemo(() => {
    const set = selected === null ? new Set(allIds) : selected;
    return allIds.filter((id) => set.has(id));
  }, [allIds, selected]);
  const toggle = (id) =>
    setSelected((prev) => {
      const next = new Set(prev === null ? allIds : prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const byId = useMemo(() => Object.fromEntries((features.data ? features.data.features : []).map((r) => [r.session_id, r])), [features.data]);
  const chosenRows = useMemo(() => {
    const rows = chosen.map((id) => byId[id]).filter(Boolean);
    if (sortKey !== 'session_id') rows.sort((a, b) => b[sortKey] - a[sortKey]);
    return rows;
  }, [chosen, byId, sortKey]);

  const groupNames = useMemo(() => (groups.data ? groups.data.groups.map((g) => g.group) : []), [groups.data]);
  const colorFor = (name) => {
    const i = groupNames.indexOf(name);
    return i >= 0 && i < t.series.length ? t.series[i] : t.muted;
  };

  return (
    <>
      <section className="card">
        <div className="card-head">
          <h2>
            Compare palpations <span className="hint">{chosen.length} of {allIds.length} sessions selected</span>
          </h2>
          <div className="toolbar">
            <button type="button" className="btn small" onClick={() => setSelected(null)}>All</button>
            <button type="button" className="btn small" onClick={() => setSelected(new Set())}>None</button>
            <SegmentedControl
              options={[{ value: 'session_id', label: 'By id' }, { value: 'area_palpated_pct', label: 'By area' }, { value: 'mean_pressure', label: 'By pressure' }, { value: 'sites_per_min', label: 'By rate' }]}
              value={sortKey}
              onChange={setSortKey}
              label="Order"
            />
          </div>
        </div>
        <StatePanel {...features} skeletonHeight={48} unavailableText="The feature table is not available yet.">
          {features.data && (
            <div className="chips" role="group" aria-label="Sessions to compare">
              {features.data.features.map((r) => {
                const on = chosen.includes(r.session_id);
                return (
                  <button type="button" key={r.session_id} className={`chip ${on ? 'on' : ''}`} aria-pressed={on} onClick={() => toggle(r.session_id)} title={`${r.participant_id} · ${r.experience_level}`}>
                    {r.session_id}
                    {r.has_pressure_pad ? <i className="dot" aria-label="has pressure pad" /> : null}
                  </button>
                );
              })}
            </div>
          )}
        </StatePanel>
      </section>

      <Tabs tabs={TABS} value={tab} onChange={setTab} label="Comparison views" />

      {tab === 'paths' && <SimilarityView isDark={isDark} onOpenSession={onOpenSession} sessionIds={chosen} />}

      {tab === 'pressure' && features.data && chosenRows.length > 0 && (
        <div role="tabpanel" className="review">
          <PressureBoxes sessionIds={chosenRows.map((r) => r.session_id)} isDark={isDark} />
        </div>
      )}

      {tab === 'features' && features.data && chosenRows.length > 0 && (
        <>
          <div className="details-head">
            <h2>Side by side</h2>
            <span className="hint">top view, one scale; colour = peak pressure band, circle = left, square = right · click a tile to open</span>
          </div>
          <div className="thumb-grid">
            {chosenRows.map((r) => (
              <PatternThumb key={r.session_id} sessionId={r.session_id} feature={r} isDark={isDark} onOpen={onOpenSession} />
            ))}
          </div>

          <div className="details-head">
            <h2>Per session</h2>
          </div>
          <div className="compare-grid bars">
            {BAR_FEATURES.map((key) => {
              const f = FEATURES.find((x) => x.key === key);
              const scale = f.scale || 1;
              return (
                <section className="card" key={key}>
                  <div className="card-head">
                    <h2>
                      {f.label} <span className="hint">{f.chartUnit || f.unit}</span>
                    </h2>
                  </div>
                  <Plot
                    data={[
                      {
                        type: 'bar',
                        orientation: 'h',
                        y: chosenRows.map((r) => r.session_id),
                        x: chosenRows.map((r) => r[key] * scale),
                        marker: { color: t.series[0], line: { width: 0 } },
                        hovertemplate: '%{y}: %{x:.2f}<extra></extra>',
                      },
                    ]}
                    layout={baseLayout(isDark, {
                      height: Math.max(140, 22 * chosenRows.length + 50),
                      margin: { l: 56, r: 12, t: 4, b: 28 },
                      bargap: 0.35,
                      showlegend: false,
                      xaxis: { rangemode: 'tozero', showgrid: true, zeroline: false },
                      yaxis: { autorange: 'reversed', showgrid: false, zeroline: false, tickfont: { size: 14, color: t.textSecondary } },
                    })}
                    onClick={(e) => {
                      const id = e.points && e.points[0] && e.points[0].y;
                      if (id && onOpenSession) onOpenSession(id);
                    }}
                    config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
                    useResizeHandler
                    style={{ width: '100%', height: Math.max(140, 22 * chosenRows.length + 50) }}
                  />
                </section>
              );
            })}
            <section className="card">
              <div className="card-head">
                <h2>
                  Pressure bands <span className="hint">share of contact time</span>
                </h2>
              </div>
              <Plot
                data={BAND_ORDER.map((b) => ({
                  type: 'bar',
                  orientation: 'h',
                  name: b,
                  y: chosenRows.map((r) => r.session_id),
                  x: chosenRows.map((r) => 100 * r[`${b}_frac`]),
                  marker: { color: bands[b], line: { width: 0 } },
                  hovertemplate: `%{y}: %{x:.0f} % ${b}<extra></extra>`,
                }))}
                layout={baseLayout(isDark, {
                  height: Math.max(140, 22 * chosenRows.length + 50),
                  margin: { l: 56, r: 12, t: 4, b: 28 },
                  barmode: 'stack',
                  bargap: 0.35,
                  showlegend: true,
                  legend: { orientation: 'h', x: 0, y: 1.12, font: { size: 14, color: t.textSecondary } },
                  xaxis: { range: [0, 100], showgrid: true, zeroline: false, ticksuffix: ' %' },
                  yaxis: { autorange: 'reversed', showgrid: false, zeroline: false, tickfont: { size: 14, color: t.textSecondary } },
                })}
                config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
                useResizeHandler
                style={{ width: '100%', height: Math.max(140, 22 * chosenRows.length + 50) }}
              />
            </section>
          </div>
        </>
      )}

      {tab === 'features' && (
      <>
      <div className="details-head">
        <h2>By group</h2>
        <span className="hint">metadata groups across all ingested sessions</span>
      </div>
      <section className="card">
        <div className="card-head">
          <h2>
            Group comparison <span className="hint">{features.data ? `${features.data.n} sessions` : 'per-session features from module C'}</span>
          </h2>
          <SegmentedControl options={GROUP_BY} value={by} onChange={setBy} label="Group by" />
        </div>
        <StatePanel {...groups} skeletonHeight={140} unavailableText="Group statistics are not available yet.">
          {groups.data && (
            <div className="table-wrap">
              <table className="data compare">
                <thead>
                  <tr>
                    <th>{humanise(by)}</th>
                    <th>n</th>
                    {FEATURES.map((f) => (
                      <th key={f.key}>
                        {f.label}
                        {f.unit ? <span className="hint"> {f.unit}</span> : null}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {groups.data.groups.map((g) => (
                    <tr key={g.group}>
                      <td>
                        <i className="swatch" style={{ background: colorFor(g.group) }} /> {g.group}
                      </td>
                      <td className="tabular">{g.n}</td>
                      {FEATURES.map((f) => (
                        <td key={f.key} className="tabular">
                          {f.fmt(g.means[f.key])}
                          {g.n > 1 && <span className="sub"> ± {f.fmt(g.sds[f.key]).replace(/^0:/, '')}</span>}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="hint">mean ± standard deviation across sessions in the group</p>
            </div>
          )}
        </StatePanel>
      </section>

      <StatePanel {...features} skeletonHeight={300} unavailableText="The feature table is not available yet.">
        {features.data && groups.data && (
          <>
            {features.data.notes.length > 0 && (
              <ul className="report-notes" style={{ margin: '0 0 0.5rem' }}>
                {features.data.notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            )}
            <div className="compare-grid">
              {FEATURES.filter((f) => ['area_palpated_pct', 'mean_pressure', 'peak_pressure', 'deep_frac', 'sites_per_min', 'mean_dwell_s'].includes(f.key)).map((f) => {
                const rows = features.data.features;
                const scale = f.scale || 1;
                const perGroup = groupNames.map((name) => rows.filter((r) => groupOf(r, by) === name));
                return (
                  <section className="card" key={f.key}>
                    <div className="card-head">
                      <h2>
                        {f.label} <span className="hint">{f.chartUnit || f.unit}</span>
                      </h2>
                    </div>
                    <Plot
                      data={[
                        ...perGroup.map((rs, gi) => ({
                          type: 'scatter',
                          mode: 'markers',
                          name: groupNames[gi],
                          x: rs.map((r) => gi + jitter(r.session_id)),
                          y: rs.map((r) => r[f.key] * scale),
                          customdata: rs.map((r) => r.session_id),
                          marker: { size: 9, color: colorFor(groupNames[gi]), line: { color: t.surface, width: 1 } },
                          hovertemplate: '%{customdata}<br>%{y:.2f}<extra></extra>',
                        })),
                        {
                          type: 'scatter',
                          mode: 'markers',
                          name: 'group mean',
                          x: groupNames.map((_, gi) => gi),
                          y: groups.data.groups.map((g) => g.means[f.key] * scale),
                          marker: { symbol: 'line-ew', size: 26, color: t.text, line: { width: 2, color: t.text } },
                          hovertemplate: 'mean %{y:.2f}<extra></extra>',
                        },
                      ]}
                      layout={baseLayout(isDark, {
                        height: 230,
                        margin: { l: 44, r: 8, t: 6, b: 34 },
                        showlegend: false,
                        xaxis: { tickmode: 'array', tickvals: groupNames.map((_, i) => i), ticktext: groupNames, range: [-0.6, groupNames.length - 0.4], showgrid: false, zeroline: false },
                        yaxis: { rangemode: 'tozero', title: { text: f.chartUnit || f.unit } },
                      })}
                      onClick={(e) => {
                        const id = e.points && e.points[0] && e.points[0].customdata;
                        if (id && onOpenSession) onOpenSession(id);
                      }}
                      config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
                      useResizeHandler
                      style={{ width: '100%', height: 230 }}
                    />
                  </section>
                );
              })}
            </div>

            <section className="card">
              <div className="card-head">
                <h2>
                  Sessions <span className="hint">one row per ingested session · click to open</span>
                </h2>
              </div>
              <div className="table-wrap">
                <table className="data compare">
                  <thead>
                    <tr>
                      <th aria-label="selected"></th>
                      <th>Session</th>
                      <th>Participant</th>
                      <th>Role</th>
                      <th>Level</th>
                      <th>Pad</th>
                      {FEATURES.map((f) => (
                        <th key={f.key}>
                          {f.label}
                          {f.unit ? <span className="hint"> {f.unit}</span> : null}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {features.data.features.map((r) => (
                      <tr key={r.session_id} className="clickable" onClick={() => onOpenSession && onOpenSession(r.session_id)}>
                        <td onClick={(e) => e.stopPropagation()}>
                          <input type="checkbox" checked={chosen.includes(r.session_id)} onChange={() => toggle(r.session_id)} aria-label={`compare ${r.session_id}`} />
                        </td>
                        <td>
                          <i className="swatch" style={{ background: colorFor(groupOf(r, by)) }} /> {r.session_id}
                        </td>
                        <td>{r.participant_id}</td>
                        <td>{r.role}</td>
                        <td>{r.experience_level}</td>
                        <td>{r.has_pressure_pad ? 'yes' : 'no'}</td>
                        {FEATURES.map((f) => (
                          <td key={f.key} className="tabular">
                            {f.fmt(r[f.key])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </StatePanel>
      </>
      )}
    </>
  );
}
