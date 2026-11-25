import { useMemo } from "react";
import type { Dataset, Exam, Surface } from "../../lib/api";
import { cellCanvas, paintCoverage, paintPad, paintRecent, rgb } from "../../lib/colours";
import type { Finger, Path } from "../../lib/draw/mapPainter";
import { countUpTo, coverageSoFar, dwellBetween, fingerOffsets, HANDS, valueAt } from "../../lib/timeline";
import Legend from "./Legend";
import MapCanvas, { HeatRect } from "./MapCanvas";
import PressurePlot from "./PressurePlot";

export type MapMode = "recent" | "coverage";

interface PaneOptions {
  dataset: Dataset;
  surface: Surface | null;
  exam: Exam | null;
  time: number;
  trail: number;
  showMissed: boolean;
  coverageFollows: boolean;      // false = the coverage map shows the whole examination
  padFrames: Uint8Array | null;  // when set, the live map shows the pressure pad instead of finger heat
  ghost: Path | null;
  showLumps: boolean;
}

/**
 * One examination on screen: map(s) plus pressure plot, at time `time`.
 * Review uses two maps (last X seconds + coverage), Compare one map per examination.
 */
export default function ExamPane({ modes, onSeek, legend = true, ...o }: PaneOptions & {
  modes: MapMode[]; onSeek: (t: number) => void; legend?: boolean;
}) {
  const { exam, time, trail, dataset } = o;
  const c = exam?.samples;
  const i1 = c ? countUpTo(c.t, time) : 0;
  const i0 = c ? countUpTo(c.t, time - trail - 1e-9) : 0;

  const fingers: Finger[] = [];
  const trails: Record<number, Path> = {};
  if (c) {
    for (const h of HANDS) {
      const x = valueAt(c.t, c[`x${h}`], time), z = valueAt(c.t, c[`z${h}`], time);
      fingers.push({ hand: h, x, z, force: valueAt(c.t, c[`f${h}`], time) });
      trails[h] = { x: [...c[`x${h}`].slice(i0, i1), x], z: [...c[`z${h}`].slice(i0, i1), z] };
    }
  }

  return (
    <div className="pane">
      <div className="maps">
        {modes.map((mode) => (
          <PaneMap key={mode} {...o} mode={mode} i0={i0} i1={i1} fingers={fingers} trails={mode === "recent" ? trails : {}} />
        ))}
      </div>
      <PressurePlot exam={exam} settings={dataset.settings} time={time} onSeek={onSeek} />
      {legend && <Legend settings={dataset.settings} />}
    </div>
  );
}

function PaneMap({ dataset, surface, exam, time, trail, showMissed, coverageFollows, padFrames, ghost, showLumps,
  mode, i0, i1, fingers, trails }: PaneOptions & {
  mode: MapMode; i0: number; i1: number; fingers: Finger[]; trails: Record<number, Path>;
}) {
  const grid = dataset.grid;
  const offsets = useMemo(() => fingerOffsets(grid, dataset.settings), [grid, dataset.settings]);
  const layer = useMemo(() => cellCanvas(grid), [grid]);
  const padLayer = useMemo(() => cellCanvas({ nx: dataset.pad.rows, nz: dataset.pad.cols }), [dataset.pad]);
  const recent = useMemo(() => new Float32Array(grid.nx * grid.nz), [grid]);
  const pad = mode === "recent" ? padFrames : null;

  // the heat picture only changes when a sample enters or leaves the window, so key it on that
  const key = !exam ? "none" : pad ? `p${i1}` : mode === "recent" ? `r${i0}:${i1}`
    : `c${coverageFollows ? i1 : -1}:${showMissed}`;
  const heat = useMemo((): { canvas: HTMLCanvasElement; rect: HeatRect | null } | null => {
    if (!exam) return null;
    const s = dataset.settings;
    if (pad) {
      const size = dataset.pad.rows * dataset.pad.cols, i = Math.max(i1 - 1, 0);
      paintPad(padLayer.image, pad.subarray(i * size, (i + 1) * size), rgb(s.padColours[0]), rgb(s.padColours[1]), s.padDisplayMax);
      padLayer.ctx.putImageData(padLayer.image, 0, 0);
      const p = dataset.pad;
      return { canvas: padLayer.canvas, rect: { x0: p.x0, z0: p.z0, width: p.cols * p.pitch, height: p.rows * p.pitch } };
    }
    if (mode === "recent") {
      dwellBetween(exam, i0, i1, grid, s, offsets, recent);
      paintRecent(layer.image, recent);
    } else {
      const first = exam.firstTouch;
      const examined = coverageFollows ? (i: number) => first[i] >= 0 && first[i] <= time : (i: number) => exam.dwell[i] > 0;
      paintCoverage(layer.image, exam.dwell, examined, grid, showMissed ? rgb(s.missedColour) : null);
    }
    layer.ctx.putImageData(layer.image, 0, 0);
    return { canvas: layer.canvas, rect: null };       // MapCanvas redraws on every render
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, exam, dataset]);

  const title = mode === "recent" && pad ? "Pressure pad under the model, right now"
    : mode === "recent" ? `Last ${trail} seconds`
      : coverageFollows ? "Coverage so far" : "Coverage: whole examination";
  return (
    <MapCanvas dataset={dataset} surface={surface} title={title} heat={heat?.canvas ?? null} heatRect={heat?.rect ?? null}
      trails={trails} fingers={exam ? fingers : []} ghost={ghost} showLumps={showLumps} />
  );
}

/** Numbers for "right now", shown beside the pane. */
export function paneReadout(exam: Exam, dataset: Dataset, time: number) {
  const forces: Record<number, number> = {};
  for (const h of HANDS) forces[h] = valueAt(exam.samples.t, exam.samples[`f${h}`], time);
  const phase = exam.phases.find((p) => p.start <= time && time <= p.end)?.label ?? "";
  return { forces, phase, coveragePct: coverageSoFar(exam, dataset.grid, time) };
}

/** A reference path (for example a senior's): only the parts where a finger is touching. */
export function ghostPath(exam: Exam | null, contactForce: number): Path | null {
  if (!exam) return null;
  const c = exam.samples;
  const lead = (i: number) => (c.f2[i] > c.f1[i] ? 2 : 1);
  const on = (i: number) => Math.max(c.f1[i], c.f2[i]) > contactForce;
  return { x: c.t.map((_, i) => (on(i) ? c[`x${lead(i)}`][i] : NaN)), z: c.t.map((_, i) => (on(i) ? c[`z${lead(i)}`][i] : NaN)) };
}
