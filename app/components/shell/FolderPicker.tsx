import { useEffect, useState } from "react";
import { api, FolderListing } from "../../lib/api";
import { showError } from "../../lib/log";

const VERSION_NAMES: Record<string, string> = { raw: "raw", hff: "high force filtered", maf: "moving average" };

/**
 * Pick the data folder on the backend machine. The browser cannot hand a folder path to the
 * server, so the backend lists folders (starting at data/ in the repo) and you click through them,
 * or "Browse…" asks the backend to open the computer's own folder window and send back the path.
 */
export default function FolderPicker({ start, onOpen, onClose }: {
  start: string | null; onOpen: (path: string) => void; onClose: () => void;
}) {
  const [listing, setListing] = useState<FolderListing | null>(null);
  const [typed, setTyped] = useState("");
  const [browsing, setBrowsing] = useState(false);

  const go = (path?: string) => {
    api.folders(path).then((l) => { setListing(l); setTyped(l.path); }).catch(showError);
  };
  useEffect(() => go(start ?? undefined), [start]);

  /** Finder / Explorer: open the chosen folder straight away if it holds recordings, else show it here. */
  const browse = () => {
    setBrowsing(true);
    api.chooseFolder(listing?.path)
      .then(async ({ path }) => {
        if (!path) return;
        const l = await api.folders(path);
        if (l.versions.length || l.csvCount) onOpen(l.path);
        else { setListing(l); setTyped(l.path); }
      })
      .catch(showError)
      .finally(() => setBrowsing(false));
  };

  const usable = listing && (listing.versions.length > 0 || listing.csvCount > 0);
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal folder-picker" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Choose the data folder">
        <h3>Choose the data folder</h3>
        <p className="hint">
          The folder that holds the lab&apos;s version folders (<i>raw data</i>, <i>high force filtered</i>,{" "}
          <i>Moving average filter</i>), or a folder of recording CSVs. The default is <code>data/</code> in the repo.
        </p>
        <form className="path-row" onSubmit={(e) => { e.preventDefault(); go(typed); }}>
          <button type="button" disabled={!listing?.parent} onClick={() => listing?.parent && go(listing.parent)}>↑ Up</button>
          <input value={typed} onChange={(e) => setTyped(e.target.value)} spellCheck={false} />
          <button type="submit">Go</button>
          <button type="button" className="primary" onClick={browse} disabled={browsing}
            title="Open your computer's folder window (Finder / Explorer)">
            {browsing ? "Waiting…" : "Browse…"}
          </button>
        </form>
        {browsing && <p className="hint">A folder window has opened. It may be behind this browser window.</p>}
        <ul className="folder-list">
          {listing?.folders.map((f) => (
            <li key={f.path}><button className="link" onClick={() => go(f.path)}>📁 {f.name}</button></li>
          ))}
          {listing && !listing.folders.length && <li className="hint">No folders inside this one.</li>}
        </ul>
        <p className="hint">
          {!listing ? "Loading…"
            : listing.versions.length ? `Found: ${listing.versions.map((v) => VERSION_NAMES[v] ?? v).join(", ")}.`
              : listing.csvCount ? `${listing.csvCount} recording file(s) here.`
                : "No recordings in this folder."}
        </p>
        <div className="modal-actions">
          <button onClick={onClose}>Cancel</button>
          <button className="primary" disabled={!usable} onClick={() => listing && onOpen(listing.path)}>Open this folder</button>
        </div>
      </div>
    </div>
  );
}
