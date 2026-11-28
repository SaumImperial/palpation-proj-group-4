// Looking things up in an examination at a moment in time.

import { Exam, GridInfo, Settings } from "./api";

export const HANDS = [1, 2] as const;

/** Number of samples with time <= t. */
export function countUpTo(times: number[], t: number): number {
  let lo = 0, hi = times.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (times[mid] <= t) lo = mid + 1; else hi = mid;
  }
  return lo;
}

/** Value of a column at time t, interpolated between the 10-per-second samples. */
export function valueAt(times: number[], values: number[], t: number): number {
  const i = countUpTo(times, t);
  if (i <= 0) return values[0];
  if (i >= times.length) return values[values.length - 1];
  const span = times[i] - times[i - 1];
  const f = span > 0 ? (t - times[i - 1]) / span : 0;
  return values[i - 1] + f * (values[i] - values[i - 1]);
}

/** Time of the first press: the first sample where either finger is above the contact force for
 *  `hold` samples in a row (so a single noisy reading does not count). null if it never presses. */
export function firstPress(samples: Exam["samples"], contactForce: number, hold = 3): number | null {
  let best: number | null = null;
  for (const h of HANDS) {
    const f = samples[`f${h}`];
    let run = 0;
    for (let i = 0; i < f.length; i += 1) {
      run = f[i] > contactForce ? run + 1 : 0;
      if (run === hold) {
        const t = samples.t[i - hold + 1];
        if (best === null || t < best) best = t;
        break;
      }
    }
  }
  return best;
}

export function forceLevel(force: number, s: Settings): "none" | "light" | "medium" | "deep" {
  if (force <= s.contactForce) return "none";
  if (force < s.lightMax) return "light";
  return force < s.mediumMax ? "medium" : "deep";
}

/** Which cells one fingertip covers, as offsets from the cell under it. */
export function fingerOffsets(grid: GridInfo, s: Settings): [number, number][] {
  const r = Math.ceil(s.fingerRadius / grid.cell);
  const out: [number, number][] = [];
  for (let di = -r; di <= r; di++)
    for (let dj = -r; dj <= r; dj++)
      if (Math.hypot(di, dj) * grid.cell <= s.fingerRadius) out.push([di, dj]);
  return out;
}

/** Seconds of contact per cell for samples from..to (same rule as the Python CoverageGrid). */
export function dwellBetween(exam: Exam, from: number, to: number, grid: GridInfo, s: Settings,
                             offsets: [number, number][], out: Float32Array): void {
  out.fill(0);
  const c = exam.samples;
  for (const h of HANDS) {
    const xs = c[`x${h}`], zs = c[`z${h}`], fs = c[`f${h}`];
    for (let i = from; i < to; i++) {
      if (!(fs[i] > s.contactForce)) continue;
      const ix = Math.floor((xs[i] - grid.x0) / grid.cell), iz = Math.floor((zs[i] - grid.z0) / grid.cell);
      for (const [di, dj] of offsets) {
        const a = ix + di, b = iz + dj;
        if (a >= 0 && a < grid.nx && b >= 0 && b < grid.nz) out[a * grid.nz + b] += c.dt[i];
      }
    }
  }
}

/** Percentage of the breast area touched by time t. */
export function coverageSoFar(exam: Exam, grid: GridInfo, t: number): number {
  let touched = 0, total = 0;
  for (let i = 0; i < grid.anyBreast.length; i++) {
    if (!grid.anyBreast[i]) continue;
    total++;
    if (exam.firstTouch[i] >= 0 && exam.firstTouch[i] <= t) touched++;
  }
  return total ? (100 * touched) / total : 0;
}
