import { getReport } from '../api.js';
import { formatDuration, formatNumber, humanise } from '../lib/format.js';
import { useAsync } from '../lib/useAsync.js';
import StatePanel from './StatePanel.jsx';

function MeterList({ rows, total, unit = 's', sub }) {
  const max = Math.max(total || 0, ...rows.map((r) => r.value));
  return (
    <div className="meter-list">
      {rows.map((r) => (
        <div className="meter" key={r.name}>
          <span className="name" title={r.name}>
            {r.name}
          </span>
          <div className="track" aria-hidden="true">
            <div className="fill" style={{ width: `${max > 0 ? (100 * r.value) / max : 0}%` }} />
          </div>
          <span className="fig">
            {unit === 's' ? formatDuration(r.value) : formatNumber(r.value, 1)}
            {sub && total > 0 && <div className="sub">{Math.round((100 * r.value) / total)}%</div>}
          </span>
        </div>
      ))}
    </div>
  );
}

export default function ReportCard({ sessionId }) {
  const state = useAsync(() => getReport(sessionId), [sessionId]);

  return (
    <StatePanel {...state} skeletonHeight={120} unavailableText="The analysis module has not produced a summary for this recording yet.">
      {state.data && <ReportBody report={state.data} />}
    </StatePanel>
  );
}

function ReportBody({ report }) {
  const bands = report.time_per_pressure_band.map((b) => ({
    name: `${humanise(b.band)} (${b.low}${b.high === null || b.high === undefined ? '+' : `–${b.high}`} ${report.pressure_units})`,
    value: b.time_s,
  }));
  const quadrants = Object.entries(report.time_per_quadrant_s).map(([k, v]) => ({ name: humanise(k), value: v }));

  return (
    <>
      <div className="tiles">
        <div className="tile">
          <div className="k">Area palpated</div>
          <div className="v">
            {formatNumber(report.area_palpated_pct, 1)}
            <span className="u">%</span>
          </div>
        </div>
        <div className="tile">
          <div className="k">Mean pressure</div>
          <div className="v">
            {formatNumber(report.mean_pressure, 2)}
            <span className="u">{report.pressure_units}</span>
          </div>
        </div>
        <div className="tile">
          <div className="k">Peak pressure</div>
          <div className="v">
            {formatNumber(report.peak_pressure, 2)}
            <span className="u">{report.pressure_units}</span>
          </div>
        </div>
        <div className="tile">
          <div className="k">Duration</div>
          <div className="v">
            {formatDuration(report.duration_s)}
            <span className="u">min</span>
          </div>
        </div>
      </div>
      <div className="grid-3" style={{ marginTop: 16 }}>
        <section className="card">
          <div className="card-head">
            <h2>
              Time per pressure band <span className="hint">share of session</span>
            </h2>
          </div>
          <MeterList rows={bands} total={report.duration_s} sub />
        </section>
        <section className="card">
          <div className="card-head">
            <h2>
              Time per quadrant <span className="hint">share of session</span>
            </h2>
          </div>
          <MeterList rows={quadrants} total={report.duration_s} sub />
        </section>
        <section className="card">
          <div className="card-head">
            <h2>
              Lump contact <span className="hint">{report.lump_contacts.length} lumps</span>
            </h2>
          </div>
          <table className="data">
            <thead>
              <tr>
                <th>Lump</th>
                <th className="num">Time near</th>
                <th className="num">First contact</th>
              </tr>
            </thead>
            <tbody>
              {report.lump_contacts.map((c) => (
                <tr key={c.lump_id}>
                  <td>{c.lump_id}</td>
                  <td className="num">{formatDuration(c.time_near_lump_s)}</td>
                  <td className="num">
                    {c.time_to_first_contact_s === null || c.time_to_first_contact_s === undefined ? <span className="muted">never</span> : formatDuration(c.time_to_first_contact_s)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
      {report.pressure && (
        <section className="card" style={{ marginTop: 16 }}>
          <div className="card-head">
            <h2>
              Pressure statistics <span className="hint">over contact frames · {report.pressure_units}</span>
            </h2>
          </div>
          <div className="table-wrap">
            <table className="data compare">
              <thead>
                <tr>
                  <th></th>
                  <th>mean</th>
                  <th>median</th>
                  <th>90th pct</th>
                  <th>max</th>
                  <th>sd</th>
                  <th>contact time</th>
                  <th>contact share</th>
                  <th>impulse N·s</th>
                </tr>
              </thead>
              <tbody>
                {[['both (stronger finger)', report.pressure.overall], ['left index', report.pressure.per_finger.left], ['right index', report.pressure.per_finger.right]].map(([label, st]) => (
                  <tr key={label}>
                    <td>{label}</td>
                    <td className="tabular">{formatNumber(st.mean, 2)}</td>
                    <td className="tabular">{formatNumber(st.median, 2)}</td>
                    <td className="tabular">{formatNumber(st.p90, 2)}</td>
                    <td className="tabular">{formatNumber(st.max, 2)}</td>
                    <td className="tabular">{formatNumber(st.std, 2)}</td>
                    <td className="tabular">{formatDuration(st.contact_time_s)}</td>
                    <td className="tabular">{Math.round(100 * st.contact_share)} %</td>
                    <td className="tabular">{formatNumber(st.impulse_ns, 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {report.notes && report.notes.length > 0 && (
        <ul className="report-notes" aria-label="How these figures were computed">
          {report.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
    </>
  );
}
