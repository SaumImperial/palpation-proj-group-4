import { useCallback, useState } from "react";
import type { Dataset } from "../../lib/api";
import { paintBoxes, paintShares } from "../../lib/draw/charts";
import { forceLevel, HANDS } from "../../lib/timeline";
import ChartCanvas from "../common/ChartCanvas";
import Est, { estimatesByKey } from "../common/Estimate";
import { useExams } from "./useExams";

const LEVELS = ["light", "medium", "deep"] as const;

/** How hard each examination pressed: force during contact as box plots, and time at each pressure. */
export default function ComparePressure({ dataset, ids, active, trim }: { dataset: Dataset; ids: string[]; active: boolean; trim: boolean }) {
  const s = dataset.settings;
  const exams = useExams(ids, active, `${trim}|${dataset.folder}|${dataset.version}`);
  const [highlight, setHighlight] = useState<string | null>(null);

  const boxes = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => {
    const items = (exams ?? []).map((e) => {
      const c = e.samples, values: number[] = [];
      for (let i = 0; i < c.t.length; i += 1) {
        const f = Math.max(...HANDS.map((hd) => c[`f${hd}`][i]));
        if (f > s.contactForce) values.push(f);
      }
      return { id: e.id, values };
    });
    const bands = [
      { low: s.contactForce, high: s.lightMax, colour: s.levelColours.light },
      { low: s.lightMax, high: s.mediumMax, colour: s.levelColours.medium },
      { low: s.mediumMax, high: 99, colour: s.levelColours.deep },
    ];
    return paintBoxes(ctx, w, h, items, bands, s.forceUnit, highlight);
  }, [exams, s, highlight]);

  const shares = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => {
    const rows = (exams ?? []).map((e) => {
      const c = e.samples, out = [0, 0, 0];
      for (let i = 0; i < c.t.length; i += 1) {
        const level = forceLevel(Math.max(...HANDS.map((hd) => c[`f${hd}`][i])), s);
        if (level !== "none") out[LEVELS.indexOf(level)] += c.dt[i];
      }
      return { id: e.id, shares: out };
    });
    return paintShares(ctx, w, h, rows, LEVELS.map((l) => s.levelColours[l]), [...LEVELS]);
  }, [exams, s]);

  return (
    <div className="pressure-grid">
      <div className="card">
        <div className="card-head">
          <h3>Force while touching<Est estimates={estimatesByKey(dataset, ["pressure_bands", "contact_force"])} /></h3>
          <span className="hint">harder-pressing finger · box = middle half, line = median, whiskers = 1.5 × box · bands shaded</span>
        </div>
        <ChartCanvas className="chart fill" paint={boxes} onPick={(id) => setHighlight((h) => (h === id ? null : id))} />
      </div>
      <div className="card">
        <div className="card-head">
          <h3>Time at each pressure<Est estimates={estimatesByKey(dataset, ["pressure_bands"])} /></h3>
          <span className="legend inline">
            {LEVELS.map((l) => <span key={l}><i className="square" style={{ background: s.levelColours[l] }} />{l}</span>)}
          </span>
        </div>
        <ChartCanvas className="chart fill" paint={shares} />
      </div>
    </div>
  );
}
