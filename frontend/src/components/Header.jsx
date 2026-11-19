import SegmentedControl from './SegmentedControl.jsx';

export default function Header({ health, onUpload, view = 'sessions', onView, me, onLogout }) {
  const status = health.status === 'ok' ? (health.data.fake_data ? 'fake data' : 'live data') : health.status === 'loading' ? 'connecting…' : 'backend offline';
  const cls = health.status === 'ok' ? 'ok' : health.status === 'error' ? 'down' : '';
  return (
    <header className="topbar">
      <div className="brand">
        <div className="logo" aria-hidden="true">
          <svg width="16" height="16" viewBox="0 0 32 32">
            <circle cx="16" cy="16" r="9" fill="none" stroke="#fff" strokeWidth="3" />
            <circle cx="16" cy="16" r="4" fill="#fff" />
          </svg>
        </div>
        <div>
          <h1>Palpation data tool</h1>
          <div className="subtitle">SiMMS sensorised breast model · clinical breast examination</div>
        </div>
      </div>
      <div className="spacer" />
      {onView && (
        <SegmentedControl options={[{ value: 'sessions', label: 'Sessions' }, { value: 'compare', label: 'Compare' }]} value={view} onChange={onView} label="View" />
      )}
      <span className={`status-dot ${cls}`} title="Backend status">
        {status}
      </span>
      <button type="button" className="btn primary" onClick={onUpload}>
        Upload session
      </button>
      {me && me.auth_required && (
        <button type="button" className="btn small" onClick={onLogout} title={`Signed in as ${me.username}`}>
          Sign out
        </button>
      )}
    </header>
  );
}
