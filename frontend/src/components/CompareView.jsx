import { useMemo, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { getFeatures, getGroups } from '../api.js';
import { formatDuration, formatNumber, humanise } from '../lib/format.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme } from '../lib/theme.js';
import SegmentedControl from './SegmentedControl.jsx';
import StatePanel from './StatePanel.jsx';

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
  { key: 'peak_pressure', label: 'Peak pressure', unit: 'N', fmt: (v) => formatNumber(v, 2) },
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

export default function CompareView({ isDark, onOpenSession }) {
  const [by, setBy] = useState('experience_level');
  const features = useAsync(getFeatures, []);
  const groups = useAsync(() => getGroups(by), [by]);
  const t = chartTheme(isDark);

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
              {FEATURES.slice(0, 6).map((f) => {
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
  );
}
