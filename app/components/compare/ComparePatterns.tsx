import { useCallback, useMemo } from "react";
import type { Dataset, Exam } from "../../lib/api";
import { paintPattern, PatternInput } from "../../lib/draw/charts";
import { clockText } from "../../lib/format";
import { forceLevel, HANDS } from "../../lib/timeline";
import ChartCanvas from "../common/ChartCanvas";
import type { TabProps } from "../tabs/types";
import { useExams } from "./useExams";

const NAVEL: [number, number] = [174.5, -16.4];   // x, z (mm), from the lab's readme

/** Every examination's search pattern from above, at one scale, so patterns can be compared at a glance. */
export default function ComparePatterns({ dataset, ids, active, trim, go }: {
  dataset: Dataset; ids: string[]; active: boolean; trim: boolean; go: TabProps["go"];
}) {
  const exams = useExams(ids, active, `${trim}|${dataset.folder}|${dataset.version}`);
  // one shared view: the breasts plus a margin, and the navel
  const view = useMemo(() => {
    const b = dataset.breasts;
    return {
      x0: Math.min(...b.map((k) => k.cx - k.radius)) - 45, x1: Math.max(NAVEL[0] + 15, ...b.map((k) => k.cx + k.radius + 45)),
      z0: Math.min(...b.map((k) => k.cz - k.radius)) - 45, z1: Math.max(...b.map((k) => k.cz + k.radius)) + 45,
    };
  }, [dataset.breasts]);
  const cols = ids.length <= 4 ? ids.length : ids.length <= 8 ? 4 : 5;
  return (
    <div className="pattern-grid" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
      {(exams ?? []).map((e) => <PatternTile key={e.id} exam={e} dataset={dataset} view={view} go={go} />)}
      {!exams && <p className="hint">Loading…</p>}
    </div>
  );
}

function PatternTile({ exam, dataset, view, go }: { exam: Exam; dataset: Dataset; view: PatternInput["view"]; go: TabProps["go"] }) {
  const s = dataset.settings;
  const paint = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => paintPattern(ctx, w, h, {
    paths: HANDS.map((hd) => ({ x: exam.samples[`x${hd}`], z: exam.samples[`z${hd}`], colour: s.handColours[String(hd)] })),
    presses: exam.pressList.map((p) => ({ x: p.x, z: p.z, hand: p.hand, t: p.t, colour: s.levelColours[forceLevel(p.peak, s)] ?? s.levelColours.light })),
    breasts: dataset.breasts, navel: NAVEL, view,
  }), [exam, dataset, view, s]);
  const m = exam.metrics;
  const minutes = (m.exam_time_s ?? exam.duration) / 60;
  const caption = `${exam.level !== "unknown" ? `${exam.level} · ` : ""}${clockText(m.exam_time_s ?? exam.duration)} · ${exam.pressList.length} presses`
    + `${minutes > 0 ? ` (${(exam.pressList.length / minutes).toFixed(1)}/min)` : ""} · ${Math.round(m.coverage_total_pct ?? 0)}% area`;
  return (
    <div className="card pattern-tile">
      <div className="tile-head">
        <button className="link" title="Open in the 2D view" onClick={() => go("review", { id: exam.id })}><b>{exam.id}</b></button>
        <span className="hint" title={caption}>{caption}</span>
      </div>
      <ChartCanvas className="chart pattern" paint={paint} />
    </div>
  );
}
