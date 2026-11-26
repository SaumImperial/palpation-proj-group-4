import { getReport, getSites } from '../lib/api.js';
import { formatDuration, formatNumber, humanise } from '../lib/format.js';
import { useAsync } from '../lib/useAsync.js';
import Icon from './Icons.jsx';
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

/** `section`: 'summary' (tiles, bands, quadrants, lumps), 'pressure' (force statistics table) or 'all'. */
export default function ReportCard({ sessionId, section = 'all' }) {
  const state = useAsync(() => getReport(sessionId), [sessionId]);
  const sites = useAsync(() => getSites(sessionId, 'both').catch(() => null), [sessionId]);

  return (
    <StatePanel {...state} skeletonHeight={120} unavailableText="The analysis module has not produced a summary for this recording yet.">
      {state.data && <ReportBody report={state.data} sites={sites.data || null} section={section} />}
    </StatePanel>
  );
}

function ReportBody({ report, sites, section }) {
  const showSummary = section !== 'pressure';
  const showPressure = section !== 'summary';
  const bands = report.time_per_pressure_band.map((b) => ({
    name: `${humanise(b.band)} (${b.low}${b.high === null || b.high === undefined ? '+' : `–${b.high}`} ${report.pressure_units})`,
    value: b.time_s,
  }));
  const quadrants = Object.entries(report.time_per_quadrant_s).map(([k, v]) => ({ name: humanise(k), value: v }));
  const underRows = Object.entries(report.time_under_mound_s || {}).map(([k, v]) => ({ name: `under ${k === 'pos_z' ? 'left' : 'right'} breast`, value: v }));
  const contact = report.pressure ? report.pressure.overall.contact_time_s : null;

  return (
    <div className="review">
      {showSummary && (
        <>
      <div className="tiles">
        <Tile icon="clock" label="Duration" value={formatDuration(report.duration_s)} unit="min" />
        <Tile icon="hand" label="Contact time" value={contact == null ? '—' : formatDuration(contact)} unit={contact == null ? '' : 'min'} />
        <Tile icon="area" label="Area palpated" value={formatNumber(report.area_palpated_pct, 1)} unit="%" />
        <Tile icon="pin" label="Palpation sites" value={sites ? formatNumber(sites.n_sites, 0) : '—'} unit={sites ? `· ${formatNumber(sites.mean_dwell_s, 1)} s dwell` : ''} />
        <Tile icon="wave" label="Mean / peak force" value={`${formatNumber(report.mean_pressure, 2)} / ${formatNumber(report.peak_pressure, 2)}`} unit={report.pressure_units} />
        <Tile icon="timer" label="Sites per minute" value={sites ? formatNumber(sites.sites_per_min, 1) : '—'} unit={sites ? '/min' : ''} />
      </div>
      <div className="grid-3">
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
          <MeterList rows={[...quadrants, ...underRows]} total={report.duration_s} sub />
          {underRows.length > 0 && <p className="hint method">&ldquo;Under&rdquo; = fingertip estimated beneath the lifted breast (inframammary fold); geometric estimate, see the Paths tab.</p>}
        </section>
        <section className="card">
          <div className="card-head">
            <h2>
              Lump contact <span className="hint">{report.lump_contacts.length} lumps</span>
            </h2>
          </div>
          {report.lump_contacts.length === 0 ? (
            <p className="hint" style={{ margin: 0 }}>
              No lump positions yet. Add them to data/lumps.csv once the lab confirms where the three tumours sit.
            </p>
          ) : (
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
          )}
        </section>
      </div>
        </>
      )}
      {showPressure && report.pressure && (
        <section className="card">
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
                  <th className="num">mean</th>
                  <th className="num">median</th>
                  <th className="num">90th pct</th>
                  <th className="num">max</th>
                  <th className="num">sd</th>
                  <th className="num">contact time</th>
                  <th className="num">contact share</th>
                  <th className="num">impulse N·s</th>
                </tr>
              </thead>
              <tbody>
                {[['both (stronger finger)', report.pressure.overall], ['left index', report.pressure.per_finger.left], ['right index', report.pressure.per_finger.right]].map(([label, st]) => (
                  <tr key={label}>
                    <td>{label}</td>
                    <td className="num">{formatNumber(st.mean, 2)}</td>
                    <td className="num">{formatNumber(st.median, 2)}</td>
                    <td className="num">{formatNumber(st.p90, 2)}</td>
                    <td className="num">{formatNumber(st.max, 2)}</td>
                    <td className="num">{formatNumber(st.std, 2)}</td>
                    <td className="num">{formatDuration(st.contact_time_s)}</td>
                    <td className="num">{Math.round(100 * st.contact_share)} %</td>
                    <td className="num">{formatNumber(st.impulse_ns, 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {showPressure && report.notes && report.notes.length > 0 && (
        <ul className="report-notes" aria-label="How these figures were computed">
          {report.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
