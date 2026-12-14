import { useEffect, useRef, useState } from "react";
import { api, Dataset, Me } from "../../lib/api";
import { clearNotices, guard, showError, showNotice } from "../../lib/log";
import { state, useAppData } from "../../lib/state";
import { GROUPS, groupOf, TABS } from "../tabs";
import type { TabKey, TabRequest } from "../tabs/types";
import { EstimatesPanel } from "../common/Estimate";
import ErrorBanner from "./ErrorBanner";
import FolderPicker from "./FolderPicker";

/** The last few folders of a path ("…/palpation-proj-group-4/data"); the full path is in the tooltip. */
function shortPath(path: string, keep = 2): string {
  const parts = path.split(/[\\/]/).filter(Boolean);
  return parts.length > keep ? `…/${parts.slice(-keep).join("/")}` : path;
}

const VERSION_HINT = "Raw data: as recorded, cleaned by the app.\n"
  + "High force filtered: the lab's copy with force spikes removed.\n"
  + "Moving average: the lab's copy with position and force smoothed.";

/**
 * The page: toolbar (data folder, version, trim), a row of tabs, the open tab filling the rest of the
 * window, and a status line. Every tab stays mounted (so it keeps its place) but only the open one fetches.
 */
export default function AppShell({ me, onLogout }: { me: Me; onLogout: () => void }) {
  const { dataset, surface, trim } = useAppData();
  const [active, setActive] = useState<TabKey>("review");
  const [lastIn, setLastIn] = useState<Record<string, TabKey>>({});     // the sub-tab last open in each group
  const [requests, setRequests] = useState<Partial<Record<TabKey, TabRequest>>>({});
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [showEstimates, setShowEstimates] = useState(false);
  const started = useRef(false);

  const go = (tab: TabKey, request?: Omit<TabRequest, "n">) => {
    if (request) setRequests((r) => ({ ...r, [tab]: { ...request, n: (r[tab]?.n ?? 0) + 1 } }));
    open(tab);
  };
  const open = (tab: TabKey) => {
    setActive(tab);
    setLastIn((l) => ({ ...l, [groupOf(tab).key]: tab }));
  };
  const group = groupOf(active);

  const load = async (next: Promise<Dataset>) => {
    setBusy(true);
    try {
      const d = await next;
      clearNotices();
      await state.setDataset(d);
      d.notes.forEach((n) => console.info(`[palpation] ${n}`));
      if (d.problems.length) {
        showNotice("warning", `${d.problems.length} file(s) could not be used and were skipped.`, d.problems.slice(0, 3).join(" "));
      }
    } catch (err) {
      showError(err);
    } finally {
      setBusy(false);
    }
  };

  // on start: carry on with whatever the backend already has loaded, otherwise the default data folder,
  // or ask for a folder if the default one holds no recordings (the desktop app's first start)
  useEffect(() => {
    if (started.current) return;      // development mode runs effects twice
    started.current = true;
    guard(async () => {
      const status = await api.status();
      if (!status.loaded && !status.defaultHasData) {
        setPicking(true);
        return;
      }
      await load(status.loaded ? api.dataset() : api.openFolder(null, "raw"));
    });
  }, []);

  const version = dataset?.version ?? "raw";
  const label = dataset?.versions.find((v) => v.key === version)?.label.toLowerCase() ?? version;
  const pads = dataset?.exams.filter((e) => e.hasPad).length ?? 0;

  return (
    <div id="app">
      <header>
        <strong className="brand">Palpation Review</strong>
        <button onClick={() => setPicking(true)} title="Choose which folder of recordings to open">Data folder…</button>
        <span className="folder-path" title={dataset?.folder}>{dataset ? shortPath(dataset.folder) : "No data loaded"}</span>
        <label title={VERSION_HINT}>
          Version:{" "}
          <select value={version} disabled={!dataset || busy} onChange={(e) => load(api.changeVersion(e.target.value))}>
            {(dataset?.versions ?? []).map((v) => (
              <option key={v.key} value={v.key} disabled={!v.available}>{v.label}</option>
            ))}
          </select>
        </label>
        <label className="check" title="Cut the waiting time before the first touch and after the last one (start and end)">
          <input type="checkbox" checked={trim} disabled={!dataset} onChange={(e) => state.setTrim(e.target.checked)} />
          Trim waiting time
        </label>
        <span className="grow" />
        {busy && <span className="hint">Loading…</span>}
        {dataset && dataset.estimates.length > 0 && (
          <button className="estimates-button" onClick={() => setShowEstimates(true)}
            title="Values the app estimated because the lab has not given them yet">
            Estimated values ({dataset.estimates.length})
          </button>
        )}
        {me.auth_required && <button className="sign-out" onClick={onLogout} title={`Signed in as ${me.username}`}>Sign out</button>}
      </header>
      <ErrorBanner />
      <nav className="tabs">
        {GROUPS.map((g) => (
          <div key={g.key} className={`tab-group${g.key === group.key ? " open" : ""}`}>
            <button className={g.key === group.key ? "active" : ""}
              onClick={() => open(lastIn[g.key] ?? g.tabs[0].key)}>{g.title}</button>
            {g.key === group.key && g.tabs.length > 1 && (
              <span className="sub-tabs">
                <i className="sub-sep" aria-hidden />
                {g.tabs.map((t) => (
                  <button key={t.key} className={t.key === active ? "on" : ""} onClick={() => open(t.key)}>{t.title}</button>
                ))}
              </span>
            )}
          </div>
        ))}
      </nav>
      <main>
        {dataset ? TABS.map(({ key, Component }) => (
          <div key={key} className="tab-host" hidden={key !== active}>
            <Component active={key === active} dataset={dataset} surface={surface} trim={trim} request={requests[key]} go={go} />
          </div>
        )) : (
          <div className="card centre-card">
            <h3>No data loaded</h3>
            <p className="hint">Choose the folder of recordings with <b>Data folder…</b> above. See data/README.md for where the files go.</p>
          </div>
        )}
      </main>
      <footer>
        {dataset ? `${dataset.exams.length} examination(s) loaded (${label}, ${pads} with pressure-pad data)` : "No data loaded"}
      </footer>
      {showEstimates && dataset && <EstimatesPanel dataset={dataset} onClose={() => setShowEstimates(false)} />}
      {picking && (
        <FolderPicker start={dataset?.folder ?? null} onClose={() => setPicking(false)}
          onOpen={(path) => { setPicking(false); load(api.openFolder(path, version)); }} />
      )}
    </div>
  );
}
