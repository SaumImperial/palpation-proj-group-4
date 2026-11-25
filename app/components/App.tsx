import { useEffect, useState } from "react";
import { api, Me, onUnauthorised } from "../lib/api";
import AppShell from "./shell/AppShell";
import ErrorBanner from "./shell/ErrorBanner";
import LoginScreen from "./shell/LoginScreen";

/** Sign-in first (when the backend asks for it), then the tabbed app. */
export default function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);   // undefined = still checking
  const [unreachable, setUnreachable] = useState(false);

  useEffect(() => {
    api.me().then(setMe).catch((err) => {
      if (err?.status === 401) setMe(null);
      else setUnreachable(true);
    });
    return onUnauthorised(() => setMe(null));
  }, []);

  if (unreachable) {
    return (
      <div className="login-wrap">
        <ErrorBanner />
        <button onClick={() => window.location.reload()}>Try again</button>
      </div>
    );
  }
  if (me === undefined) return <div className="login-wrap"><span className="hint">Connecting…</span></div>;
  if (me === null) return <LoginScreen onLoggedIn={setMe} />;
  return <AppShell key={me.username} me={me} onLogout={async () => { await api.logout(); setMe(null); }} />;
}
