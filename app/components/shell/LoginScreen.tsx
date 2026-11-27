import { FormEvent, useState } from "react";
import { api, ApiError, Me } from "../../lib/api";
import Icon from "../Icons";

/** Full-page sign-in shown while the backend requires a session cookie we do not have. */
export default function LoginScreen({ onLoggedIn }: { onLoggedIn: (me: Me) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onLoggedIn(await api.login(username.trim(), password));
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? "Wrong username or password."
        : err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-wrap">
      <form className="login card" onSubmit={submit}>
        <div className="brand-row">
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
          <input type="password" autoComplete="current-password" value={password}
            onChange={(e) => setPassword(e.target.value)} required />
        </label>
        {error && <p className="login-error" role="alert">{error}</p>}
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <p className="hint" style={{ margin: 0 }}>
          Accounts are created on the backend machine with <code>scripts/add_user.py</code>. Participant data never
          leaves this server.
        </p>
      </form>
    </div>
  );
}
