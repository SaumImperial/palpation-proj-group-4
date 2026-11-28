import { useMemo } from "react";
import type { Dataset, Exam, Surface } from "../../lib/api";
import { cellCanvas, paintCoverage, paintPad, paintRecent, rgb } from "../../lib/colours";
import type { Finger, Hint, Overlay, Path } from "../../lib/draw/mapPainter";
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
  overlays?: Overlay[];          // fixed routes such as the ideal path
  showHint?: boolean;            // arrow to the nearest area not yet examined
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

  const hint = exam && o.showHint ? nextArea(exam, dataset, time, fingers) : null;
  return (
    <div className="pane">
      <div className="maps">
        {modes.map((mode) => (
          <PaneMap key={mode} {...o} mode={mode} i0={i0} i1={i1} fingers={fingers} trails={mode === "recent" ? trails : {}} hint={hint} />
        ))}
      </div>
      <PressurePlot exam={exam} settings={dataset.settings} time={time} onSeek={onSeek} />
      {legend && <Legend dataset={dataset} />}
    </div>
  );
}

function PaneMap({ dataset, surface, exam, time, trail, showMissed, coverageFollows, padFrames, ghost, showLumps,
  overlays = [], mode, i0, i1, fingers, trails, hint }: PaneOptions & {
  mode: MapMode; i0: number; i1: number; fingers: Finger[]; trails: Record<number, Path>; hint: Hint | null;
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
      trails={trails} fingers={exam ? fingers : []} ghost={ghost} overlays={overlays} hint={hint} showLumps={showLumps} />
  );
}

/** Numbers for "right now", shown beside the pane. */
export function paneReadout(exam: Exam, dataset: Dataset, time: number) {
  const forces: Record<number, number> = {}, under: Record<number, boolean> = {};
  const i = Math.max(0, countUpTo(exam.samples.t, time) - 1), u = exam.samples.u;
  for (const h of HANDS) {
    forces[h] = valueAt(exam.samples.t, exam.samples[`f${h}`], time);
    under[h] = !!u && (u[i] & h) !== 0;        // beneath the lifted breast (estimate), with the 3D model
  }
  const phase = exam.phases.find((p) => p.start <= time && time <= p.end)?.label ?? "";
  return { forces, under, phase, coveragePct: coverageSoFar(exam, dataset.grid, time) };
}

/** A reference path (for example a senior's): only the parts where a finger is touching. */
export function ghostPath(exam: Exam | null, contactForce: number): Path | null {
  if (!exam) return null;
  const c = exam.samples;
  const lead = (i: number) => (c.f2[i] > c.f1[i] ? 2 : 1);
  const on = (i: number) => Math.max(c.f1[i], c.f2[i]) > contactForce;
  return { x: c.t.map((_, i) => (on(i) ? c[`x${lead(i)}`][i] : NaN)), z: c.t.map((_, i) => (on(i) ? c[`z${lead(i)}`][i] : NaN)) };
}

/** Centre of the nearest unexamined patch (most of a 2 cm square still untouched), from the finger pressing hardest. */
export function nextArea(exam: Exam, dataset: Dataset, t: number, fingers: Finger[]): Hint | null {
  const g = dataset.grid;
  if (!fingers.length) return null;
  const from = fingers.reduce((a, b) => (b.force > a.force ? b : a));
  if (from.force < dataset.settings.contactForce) return null;           // only while touching
  const open = (i: number) => g.anyBreast[i] === 1 && !(exam.firstTouch[i] >= 0 && exam.firstTouch[i] <= t);
  const reach = Math.round(10 / g.cell), minD = (dataset.settings.fingerRadius * 2) ** 2;
  let best = -1, bestD = Infinity;
  for (let i = 0; i < g.anyBreast.length; i++) {
    if (!open(i)) continue;
    const ix = Math.floor(i / g.nz), iz = i % g.nz;
    const x = g.x0 + (ix + 0.5) * g.cell, z = g.z0 + (iz + 0.5) * g.cell;
    const d = (x - from.x) ** 2 + (z - from.z) ** 2;
    if (d < minD || d >= bestD) continue;
    let n = 0, total = 0;
    for (let a = -reach; a <= reach; a++) for (let b = -reach; b <= reach; b++) {
      const jx = ix + a, jz = iz + b;
      if (jx < 0 || jz < 0 || jx >= g.nx || jz >= g.nz) continue;
      total++; if (open(jx * g.nz + jz)) n++;
    }
    if (n >= 0.6 * total) { bestD = d; best = i; }
  }
  if (best < 0) return null;
  return { x0: from.x, z0: from.z, x1: g.x0 + (Math.floor(best / g.nz) + 0.5) * g.cell, z1: g.z0 + ((best % g.nz) + 0.5) * g.cell };
}
