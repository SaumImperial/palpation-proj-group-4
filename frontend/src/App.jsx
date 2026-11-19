import { useEffect, useState } from 'react';
import { API_URL, getHealth, getMe, listSessions, logout, onUnauthorised } from './api.js';
import LoginScreen from './components/LoginScreen.jsx';
import Header from './components/Header.jsx';
import CompareView from './components/CompareView.jsx';
import SessionDetail from './components/SessionDetail.jsx';
import SessionList from './components/SessionList.jsx';
import UploadDialog from './components/UploadDialog.jsx';
import { classifyError } from './lib/format.js';
import { usePrefersDark } from './lib/theme.js';
import { useAsync } from './lib/useAsync.js';

export default function App() {
  const isDark = usePrefersDark();
  const [me, setMe] = useState(undefined); // undefined = unknown, null = must log in
  useEffect(() => {
    getMe().then(setMe).catch(() => setMe(null));
    return onUnauthorised(() => setMe(null));
  }, []);
  if (me === undefined) return <div className="login-wrap"><div className="skeleton" style={{ width: 320, height: 200 }} /></div>;
  if (me === null) return <LoginScreen onLoggedIn={setMe} />;
  return <Shell key={me.username} isDark={isDark} me={me} onLogout={async () => { await logout(); setMe(null); }} />;
}

function Shell({ isDark, me, onLogout }) {
  const health = useAsync(getHealth, []);
  const sessions = useAsync(listSessions, []);
  const [selectedId, setSelectedId] = useState(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [view, setView] = useState('sessions');

  useEffect(() => {
    if (sessions.status === 'ok' && sessions.data.sessions.length > 0 && !selectedId) {
      setSelectedId(sessions.data.sessions[0].id);
    }
  }, [sessions.status, sessions.data, selectedId]);

  const list = sessions.status === 'ok' ? sessions.data.sessions : [];
  const retryAll = () => {
    health.retry();
    sessions.retry();
  };

  return (
    <div className="shell">
      <Header health={health} onUpload={() => setUploadOpen(true)} view={view} onView={setView} me={me} onLogout={onLogout} />
      <div className="layout">
        <aside className="sidebar">
          {sessions.status === 'loading' && (
            <div style={{ padding: 14, display: 'grid', gap: 8 }}>
              <div className="skeleton" style={{ height: 32 }} />
              {[...Array(8)].map((_, i) => (
                <div className="skeleton" key={i} style={{ height: 52 }} />
              ))}
            </div>
          )}
          {sessions.status === 'error' && (
            <div className="empty">
              {classifyError(sessions.error) === 'unavailable' ? 'The session list is not available yet: the data layer has not been wired in.' : sessions.error.message}
              <div style={{ marginTop: 10 }}>
                <button type="button" className="btn small" onClick={retryAll}>
                  Retry
                </button>
              </div>
            </div>
          )}
          {sessions.status === 'ok' && (
            <SessionList
              sessions={list}
              selectedId={view === 'sessions' ? selectedId : null}
              onSelect={(id) => {
                setSelectedId(id);
                setView('sessions');
              }}
            />
          )}
        </aside>
        <main className="main">
          {health.status === 'error' && (
            <div className="banner" role="alert">
              <span>
                Backend unreachable at <code>{API_URL || window.location.origin}</code>. Start it with <code>FAKE_DATA=1 uvicorn app.main:app --port 8000</code> from <code>backend/</code>.
              </span>
              <button type="button" className="btn small" onClick={retryAll}>
                Retry
              </button>
            </div>
          )}
          {view === 'compare' ? (
            <CompareView isDark={isDark} onOpenSession={(id) => { setSelectedId(id); setView('sessions'); }} />
          ) : selectedId ? (
            <SessionDetail key={selectedId} sessionId={selectedId} isDark={isDark} />
          ) : (
            sessions.status === 'ok' && <div className="empty">No sessions yet. Upload one to get started.</div>
          )}
        </main>
      </div>
      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} onUploaded={() => sessions.retry()} />
    </div>
  );
}
