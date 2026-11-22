import { useEffect, useState } from 'react';
import { API_URL, getHealth, getMe, listSessions, logout, onUnauthorised } from './api.js';
import LoginScreen from './components/LoginScreen.jsx';
import Rail from './components/Rail.jsx';
import CompareView from './components/CompareView.jsx';
import SessionDetail from './components/SessionDetail.jsx';
import SessionList from './components/SessionList.jsx';
import UploadDialog from './components/UploadDialog.jsx';
import { classifyError } from './lib/format.js';
import { useTheme } from './lib/theme.js';
import { useAsync } from './lib/useAsync.js';

export default function App() {
  const theme = useTheme();
  const [me, setMe] = useState(undefined); // undefined = unknown, null = must log in
  useEffect(() => {
    getMe().then(setMe).catch(() => setMe(null));
    return onUnauthorised(() => setMe(null));
  }, []);
  if (me === undefined) return <div className="login-wrap"><div className="skeleton" style={{ width: 320, height: 200 }} /></div>;
  if (me === null) return <LoginScreen onLoggedIn={setMe} theme={theme} />;
  return <Shell key={me.username} theme={theme} me={me} onLogout={async () => { await logout(); setMe(null); }} />;
}

/** Views: the sessions table, one session's review, or the comparison. */
function Shell({ theme, me, onLogout }) {
  const isDark = theme.isDark;
  const health = useAsync(getHealth, []);
  const sessions = useAsync(listSessions, []);
  const [selectedId, setSelectedId] = useState(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [view, setView] = useState('sessions');

  const list = sessions.status === 'ok' ? sessions.data.sessions : [];
  const retryAll = () => {
    health.retry();
    sessions.retry();
  };
  const openSession = (id) => {
    setSelectedId(id);
    setView('session');
  };
  const go = (next) => {
    if (next === 'sessions' && view === 'sessions' && selectedId) return;
    setView(next);
  };

  return (
    <div className="shell">
      <Rail view={view} onView={go} onUpload={() => setUploadOpen(true)} health={health} theme={theme} me={me} onLogout={onLogout} />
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
        {view === 'compare' && <CompareView isDark={isDark} onOpenSession={openSession} />}
        {view === 'session' && selectedId && (
          <SessionDetail key={selectedId} sessionId={selectedId} sessions={list} isDark={isDark} health={health} onBack={() => setView('sessions')} onSwitch={openSession} />
        )}
        {view === 'sessions' && (
          <>
            {sessions.status === 'loading' && (
              <div style={{ display: 'grid', gap: 8 }}>
                <div className="skeleton" style={{ height: 40, width: 240 }} />
                {[...Array(8)].map((_, i) => (
                  <div className="skeleton" key={i} style={{ height: 44 }} />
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
            {sessions.status === 'ok' && list.length === 0 && <div className="empty">No sessions yet. Upload one to get started.</div>}
            {sessions.status === 'ok' && list.length > 0 && <SessionList sessions={list} selectedId={selectedId} onSelect={openSession} />}
          </>
        )}
      </main>
      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} onUploaded={() => sessions.retry()} />
    </div>
  );
}
