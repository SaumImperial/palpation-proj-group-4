export default function SessionList({ sessions, selectedId, onSelect }) {
  if (sessions.length === 0) return <p>No sessions.</p>;
  return (
    <table>
      <thead>
        <tr>
          <th>Session</th>
          <th>Participant</th>
          <th>Role</th>
          <th>Level</th>
          <th>Date</th>
          <th>Duration (s)</th>
          <th>Pad</th>
        </tr>
      </thead>
      <tbody>
        {sessions.map((s) => (
          <tr
            key={s.id}
            onClick={() => onSelect(s.id)}
            style={{ cursor: 'pointer', fontWeight: s.id === selectedId ? 'bold' : 'normal' }}
          >
            <td>{s.id}</td>
            <td>{s.participant.id}</td>
            <td>{s.participant.role}</td>
            <td>{s.participant.experience_level}</td>
            <td>{s.date}</td>
            <td>{s.duration_s.toFixed(1)}</td>
            <td>{s.has_pressure_pad ? 'yes' : 'no'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
