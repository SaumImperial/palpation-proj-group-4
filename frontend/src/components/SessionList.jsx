import { useMemo, useState } from 'react';
import { formatDate, formatDuration, sessionMatches } from '../lib/format.js';

export default function SessionList({ sessions, selectedId, onSelect }) {
  const [query, setQuery] = useState('');
  const visible = useMemo(() => sessions.filter((s) => sessionMatches(s, query)), [sessions, query]);

  return (
    <>
      <div className="sidebar-head">
        <h2>
          Sessions
          <span className="count">
            {visible.length}
            {visible.length !== sessions.length ? ` of ${sessions.length}` : ''}
          </span>
        </h2>
        <input
          className="search"
          type="search"
          placeholder="Search id, participant, role, level…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search sessions"
        />
      </div>
      <ul className="session-list">
        {visible.length === 0 && <li className="empty">No sessions match “{query}”.</li>}
        {visible.map((s) => (
          <li key={s.id}>
            <button type="button" className="session-row" aria-current={s.id === selectedId} onClick={() => onSelect(s.id)}>
              <span className="id">{s.id}</span>
              <span className="right tabular">
                {formatDate(s.date)}
                <br />
                {formatDuration(s.duration_s)}
              </span>
              <span className="meta">
                <span>{s.participant.id}</span>
                <span className="muted">·</span>
                <span>{s.participant.role}</span>
                <span className="muted">·</span>
                <span>{s.participant.experience_level}</span>
                <span className={`badge ${s.has_pressure_pad ? 'on' : ''}`}>{s.has_pressure_pad ? 'pad' : 'no pad'}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}
