import { useEffect, useMemo, useRef, useState } from "react";
import { api, Dataset, Me } from "../../lib/api";
import { guard, showError } from "../../lib/dom";
import { clearNotices, showNotice } from "../../lib/log";
import { state } from "../../lib/state";
import { getTabs, TabDef } from "../tabs/tabs";
import View3DTab from "../tabs/View3DTab";
import ErrorBanner from "./ErrorBanner";
import FolderPicker from "./FolderPicker";

// state.onChange listeners live for the whole page, so register one that calls the current shell
let onDataChanged: () => void = () => {};
let listening = false;

const VERSION_HINT = "Raw data: as recorded, cleaned by the app.\n"
  + "High force filtered: the lab's copy with force spikes removed.\n"
  + "Moving average: the lab's copy with position and force smoothed.";

/**
 * The page: toolbar (data folder, version, trim), a row of tabs, the open tab filling the rest of
 * the window, and a status line. Only the open tab is refreshed when data changes; the others
 * catch up when they are opened.
 */
export default function AppShell({ me, onLogout }: { me: Me; onLogout: () => void }) {
  const [active, setActive] = useState("review");
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [trim, setTrim] = useState(false);
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState(false);
  const activeRef = useRef(active);
  const stale = useRef(new Set<string>());
  const hosts = useRef(new Map<string, HTMLDivElement>());

  const tabs: TabDef[] = useMemo(() => getTabs((key) => setActive(key)), []);
  const started = useRef(false);

  /** Refresh a tab if new data arrived since it was last shown. */
  const refresh = async (key: string) => {
    const tab = tabs.find((t) => t.key === key);
    if (!tab?.view || !state.dataset || !stale.current.has(key)) return;
    stale.current.delete(key);
    await tab.view.onData();
  };

  // mount each view's element once, and mark every tab stale whenever the data or trim changes
  useEffect(() => {
    for (const tab of tabs) {
      const host = hosts.current.get(tab.key);
      if (tab.view && host && !host.contains(tab.view.el)) {
        tab.view.el.classList.add("view");
        host.append(tab.view.el);
      }
    }
    onDataChanged = () => guard(async () => {
      tabs.forEach((t) => stale.current.add(t.key));
      await refresh(activeRef.current);
    });
    if (!listening) { listening = true; state.onChange(() => onDataChanged()); }
    if (started.current) return;      // development mode runs effects twice: load only once
    started.current = true;
    start();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    activeRef.current = active;
    const tab = tabs.find((t) => t.key === active);
    guard(async () => { await refresh(active); await tab?.view?.onShow?.(); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  const load = async (next: Promise<Dataset>) => {
    setBusy(true);
    try {
      const d = await next;
      clearNotices();
      await state.setDataset(d);
      setDataset(d);
      if (d.problems.length) {
        showNotice("warning", `${d.problems.length} file(s) could not be used and were skipped.`, d.problems.slice(0, 3).join(" "));
      }
    } catch (err) {
      showError(err);
    } finally {
      setBusy(false);
    }
  };

  /** On start: carry on with whatever the backend already has loaded, otherwise the default data folder. */
  const start = () => guard(async () => {
    const status = await api.status();
    await load(status.loaded ? api.dataset() : api.openFolder(null, "raw"));
  });

  const version = dataset?.version ?? "raw";
  const label = dataset?.versions.find((v) => v.key === version)?.label.toLowerCase() ?? version;
  const pads = dataset?.exams.filter((e) => e.hasPad).length ?? 0;

  return (
    <div id="app">
      <header>
        <strong className="brand">Palpation Review</strong>
        <button onClick={() => setPicking(true)} title="Choose which folder of recordings to open">Data folder…</button>
        <span className="folder-path" title={dataset?.folder}>{dataset ? dataset.folder : "No data loaded"}</span>
        <label title={VERSION_HINT}>
          Version:{" "}
          <select value={version} disabled={!dataset || busy}
            onChange={(e) => load(api.changeVersion(e.target.value))}>
            {(dataset?.versions ?? []).map((v) => (
              <option key={v.key} value={v.key} disabled={!v.available}>{v.label}</option>
            ))}
          </select>
        </label>
        <label className="check" title="Cut the time before the first touch and after the last one">
          <input type="checkbox" checked={trim} disabled={!dataset}
            onChange={(e) => { setTrim(e.target.checked); state.setTrim(e.target.checked); }} />
          Trim waiting time at start and end
        </label>
        <span className="grow" />
        {busy && <span className="hint">Loading…</span>}
        {me.auth_required && <button onClick={onLogout} title="Sign out">Sign out ({me.username})</button>}
      </header>
      <ErrorBanner />
      <nav className="tabs">
        {tabs.map((t) => (
          <button key={t.key} className={t.key === active ? "active" : ""} onClick={() => setActive(t.key)}>{t.title}</button>
        ))}
      </nav>
      <main>
        {tabs.map((t) => (
          <div key={t.key} className="tab-host" hidden={t.key !== active}
            ref={(node) => { if (node) hosts.current.set(t.key, node); }}>
            {t.react === "view3d" && <View3DTab />}
          </div>
        ))}
      </main>
      <footer>
        {dataset ? `${dataset.exams.length} examination(s) loaded (${label}, ${pads} with pressure-pad data)` : "No data loaded"}
      </footer>
      {picking && (
        <FolderPicker start={dataset?.folder ?? null} onClose={() => setPicking(false)}
          onOpen={(path) => { setPicking(false); load(api.openFolder(path, version)); }} />
      )}
    </div>
  );
}
