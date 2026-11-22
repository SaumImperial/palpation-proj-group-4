import Icon from './Icons.jsx';

function RailButton({ icon, label, current, onClick }) {
  return (
    <button type="button" className="rail-btn" aria-current={current ? 'page' : undefined} aria-label={label} onClick={onClick}>
      <Icon name={icon} />
      <span className="tip" aria-hidden="true">
        {label}
      </span>
    </button>
  );
}

/**
 * Icon-only navigation rail: pages at the top, utilities at the bottom.
 * Labels appear on hover; the dot shows backend status.
 */
export default function Rail({ view, onView, onUpload, health, theme, me, onLogout }) {
  const status = health.status === 'ok' ? 'ok' : health.status === 'error' ? 'down' : '';
  const statusText = health.status === 'ok' ? (health.data.fake_data ? 'Fake data' : 'Live data') : health.status === 'loading' ? 'Connecting' : 'Backend offline';
  return (
    <nav className="rail" aria-label="Main">
      <div className="logo" title="Palpation data tool">
        <Icon name="logo" size={24} />
      </div>
      <RailButton icon="sessions" label="Sessions" current={view === 'sessions' || view === 'session'} onClick={() => onView('sessions')} />
      <RailButton icon="compare" label="Compare" current={view === 'compare'} onClick={() => onView('compare')} />
      <RailButton icon="upload" label="Upload session" onClick={onUpload} />
      <div className="spacer" />
      <span className={`status ${status}`} title={statusText} role="status" aria-label={statusText} />
      <RailButton icon={theme.isDark ? 'sun' : 'moon'} label={theme.isDark ? 'Light theme' : 'Dark theme'} onClick={theme.toggle} />
      {me && me.auth_required && <RailButton icon="signout" label={`Sign out (${me.username})`} onClick={onLogout} />}
    </nav>
  );
}
