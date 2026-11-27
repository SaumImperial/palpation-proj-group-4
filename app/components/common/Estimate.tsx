import type { Dataset } from "../../lib/api";

/** Every estimated value, what it is based on and what it changes. Opened from the toolbar. */
export function EstimatesPanel({ dataset, onClose }: { dataset: Dataset; onClose: () => void }) {
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal estimates" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Estimated values">
        <h3>Estimated values</h3>
        <p className="hint">
          These were estimated from the recordings, not given by the lab, so any number in the app that depends on them is
          an estimate too (the last column says which). They are set in <code>api/config.py</code> (and the geometry in{" "}
          <code>data/geometry.json</code>); check them with Prof Bello&apos;s team.
        </p>
        <div className="scroll">
          <table className="metrics est-table">
            <thead><tr><th>What</th><th>Current value</th><th>Based on</th><th>Changes</th></tr></thead>
            <tbody>
              {dataset.estimates.map((e) => (
                <tr key={e.key}><td><b>{e.label}</b></td><td>{e.value}</td><td>{e.basis}</td><td>{e.usedFor}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="modal-actions"><button className="primary" onClick={onClose}>Close</button></div>
      </div>
    </div>
  );
}
