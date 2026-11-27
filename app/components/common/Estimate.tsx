import type { Dataset, Estimate } from "../../lib/api";

/** The estimates a measure depends on (by key prefix, see ESTIMATES in api/config.py). */
export function estimatesFor(dataset: Dataset, metricKey: string): Estimate[] {
  return dataset.estimates.filter((e) => e.affects.some((prefix) => metricKey.startsWith(prefix)));
}

/** Estimates by key, e.g. ["pressure_bands"]. */
export function estimatesByKey(dataset: Dataset, keys: string[]): Estimate[] {
  return dataset.estimates.filter((e) => keys.includes(e.key));
}

/**
 * A small ≈ mark: "this depends on a value we estimated". Hover for which ones; click to open the
 * full list (the "Estimated values" panel in the toolbar).
 */
export default function Est({ estimates }: { estimates: Estimate[] }) {
  if (!estimates.length) return null;
  const tip = "Depends on estimated values:\n" + estimates.map((e) => `• ${e.label}: ${e.value}`).join("\n")
    + "\n(Click for details.)";
  return (
    <button type="button" className="est" title={tip} aria-label="Depends on estimated values"
      onClick={(e) => { e.stopPropagation(); window.dispatchEvent(new CustomEvent("palpation:estimates")); }}>
      ≈
    </button>
  );
}

/** Every estimated value, what it is based on and what it changes. Opened from the toolbar or any ≈ mark. */
export function EstimatesPanel({ dataset, onClose }: { dataset: Dataset; onClose: () => void }) {
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal estimates" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Estimated values">
        <h3>Estimated values</h3>
        <p className="hint">
          These were estimated from the recordings, not given by the lab. Anything marked <span className="est static">≈</span> in
          the app depends on one of them. They are set in <code>api/config.py</code> (and the geometry in{" "}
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
