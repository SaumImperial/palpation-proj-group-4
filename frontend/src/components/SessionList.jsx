import { useMemo, useState } from 'react';
import { formatDate, formatDuration, sessionMatches } from '../lib/format.js';

/** Sessions page: a searchable table of recordings; a row opens the review. */
export default function SessionList({ sessions, selectedId, onSelect }) {
  const [query, setQuery] = useState('');
  const visible = useMemo(() => sessions.filter((s) => sessionMatches(s, query)), [sessions, query]);

  return (
    <>
      <div className="page-head">
        <div className="title">
          <span className="eyebrow">Recordings</span>
          <h1>Sessions</h1>
        </div>
        <div className="actions">
          <input className="search" type="search" placeholder="Search id, participant, role, level…" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search sessions" />
          <span className="hint">
            {visible.length}
            {visible.length !== sessions.length ? ` of ${sessions.length}` : ''} sessions
          </span>
        </div>
      </div>
      <section className="card" style={{ padding: 0 }}>
        <div className="table-wrap">
          <table className="session-table">
            <thead>
              <tr>
                <th>Session</th>
                <th>Participant</th>
                <th>Experience</th>
                <th>Role</th>
                <th>Date</th>
                <th className="num">Duration</th>
                <th>Pressure pad</th>
              </tr>
            </thead>
            <tbody>
              {visible.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty">
                    No sessions match “{query}”.
                  </td>
                </tr>
              )}
              {visible.map((s) => (
                <tr key={s.id} aria-current={s.id === selectedId} tabIndex={0} onClick={() => onSelect(s.id)} onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onSelect(s.id)}>
                  <td className="id">{s.id}</td>
                  <td>{s.participant.id}</td>
                  <td>{s.participant.experience_level}</td>
                  <td>{s.participant.role}</td>
                  <td>{formatDate(s.date)}</td>
                  <td className="num">{formatDuration(s.duration_s)}</td>
                  <td>
                    <span className={`badge ${s.has_pressure_pad ? 'on' : ''}`}>{s.has_pressure_pad ? 'pad' : 'no pad'}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
