import { useState } from 'react';
import { login } from '../lib/api.js';
import Icon from './Icons.jsx';

/** Full-page sign-in shown while the backend requires a session cookie we do not have. */
export default function LoginScreen({ onLoggedIn, theme }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const me = await login(username.trim(), password);
      onLoggedIn(me);
    } catch (err) {
      setError(err.status === 401 ? 'Wrong username or password.' : err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-wrap">
      {theme && (
        <button type="button" className="icon-btn theme-corner" onClick={theme.toggle} aria-label={theme.isDark ? 'Light theme' : 'Dark theme'} title={theme.isDark ? 'Light theme' : 'Dark theme'}>
          <Icon name={theme.isDark ? 'sun' : 'moon'} />
        </button>
      )}
      <form className="login card" onSubmit={submit}>
        <div className="brand">
          <div className="logo" aria-hidden="true">
            <Icon name="logo" size={22} />
          </div>
          <div>
            <h1>Palpation data tool</h1>
            <div className="hint">Sign in to view the recordings</div>
          </div>
        </div>
        <label className="field">
          <span>Username</span>
          <input autoFocus autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
        </label>
        <label className="field">
          <span>Password</span>
          <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        {error && (
          <p className="notice error" role="alert" style={{ margin: 0 }}>
            <span className="msg">{error}</span>
          </p>
        )}
        <button type="submit" className="btn primary" disabled={busy}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
        <p className="hint" style={{ margin: 0 }}>
          Accounts are created on the backend machine with <code>scripts/add_user.py</code>. Participant data never leaves this server.
        </p>
      </form>
    </div>
  );
}
