import { useEffect, useState } from 'react';
import { listSessions } from './api.js';
import SessionList from './components/SessionList.jsx';
import PressurePlot from './components/PressurePlot.jsx';

export default function App() {
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    listSessions()
      .then((body) => {
        setSessions(body.sessions);
        if (body.sessions.length > 0) setSelectedId(body.sessions[0].id);
      })
      .catch((err) => setError(err.message));
  }, []);

  return (
    <main style={{ fontFamily: 'sans-serif', padding: '1rem', display: 'flex', flexWrap: 'wrap', gap: '2rem' }}>
      <section>
        <h1>Palpation sessions</h1>
        {error && <p role="alert">Could not reach the backend: {error}</p>}
        <SessionList sessions={sessions} selectedId={selectedId} onSelect={setSelectedId} />
      </section>
      <section style={{ flex: 1, minWidth: '480px' }}>
        <h2>Pressure vs time</h2>
        {selectedId ? <PressurePlot sessionId={selectedId} /> : <p>Select a session.</p>}
      </section>
    </main>
  );
}
