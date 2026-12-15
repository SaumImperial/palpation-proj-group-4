import { useEffect, useState } from "react";
import { api } from "../lib/api";
import AppShell from "./shell/AppShell";
import ErrorBanner from "./shell/ErrorBanner";

/** Wait for the backend, then the tabbed app. */
export default function App() {
  const [ready, setReady] = useState(false);
  const [unreachable, setUnreachable] = useState(false);

  useEffect(() => {
    api.health().then(() => setReady(true)).catch(() => setUnreachable(true));
  }, []);

  if (unreachable) {
    return (
      <div className="login-wrap">
        <ErrorBanner />
        <button onClick={() => window.location.reload()}>Try again</button>
      </div>
    );
  }
  if (!ready) return <div className="login-wrap"><span className="hint">Connecting…</span></div>;
  return <AppShell />;
}
