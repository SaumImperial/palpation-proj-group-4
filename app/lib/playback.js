import { PALETTE } from './theme.js';

/** Index of the last timestamp <= t (binary search). */
export function frameAt(timestamps, t) {
  let lo = 0;
  let hi = timestamps.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (timestamps[mid] <= t) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

/** Tracker frame (x head->feet, y up, z across) -> viewer world (three.js, y up).
 *  z is mirrored so that, seen from above with the head at the top, the lab's
 *  z axis runs to the right as in its coordinate figure and our top-view plot. */
export function toWorld(x, y, z) {
  return [x, y, -z];
}

export const CONTACT_FORCE_N = 0.5;
export const FINGER_RADIUS_MM = 9; // flat core of the dent under the fingertip
export const DENT_RADIUS_MM = 34; // where the dent skirt rejoins the surface
export const GLOW_DEPTH_MM = 25; // dent depth shown as full glow
export const PALPATED_RADIUS_MM = 12; // a press marks tissue within this radius as palpated
export const TRAIL_S = 6;
/** Contacts estimated to be under the lifted breast (inframammary fold); same hue in the viewer, legend and Paths tab. */
export const UNDER_COLOR = '#b26bd6';

/** Smooth 0..1 skirt: 0 inside the finger core, 1 at the dent radius. */
export function dentSkirt(d) {
  let s = (d - FINGER_RADIUS_MM) / (DENT_RADIUS_MM - FINGER_RADIUS_MM);
  if (s <= 0) return 0;
  if (s >= 1) return 1;
  return s * s * (3 - 2 * s);
}

/** Band colours for the current theme (one warm hue, three steps; the light step is always labelled). */
export function bandColors(isDark = false) {
  return (isDark ? PALETTE.dark : PALETTE.light).pressure;
}
/** Light-theme band colours, for callers without a theme. */
export const BAND_COLORS = PALETTE.light.pressure;
export const BAND_ORDER = ['light', 'medium', 'deep'];

/** Name of the band a force falls in (bands ascending, [{band, low, high}]), or null below contact. */
export function bandFor(force, bands) {
  if (!bands || !bands.length) return null;
  for (const b of bands) {
    if (force >= b.low && (b.high == null || force < b.high)) return b.band;
  }
  return null;
}

/** Seconds spent in each band over a set of paths (stronger finger per frame decides). */
export function bandShares(paths) {
  if (!paths || !paths.length) return null;
  const ref = paths[0];
  const bands = ref.pressure_bands || [];
  const out = {};
  BAND_ORDER.forEach((b) => {
    out[b] = 0;
  });
  const n = ref.timestamps_s.length;
  for (let i = 0; i < n; i += 1) {
    let f = 0;
    for (const d of paths) if (d.force_n[i] > f) f = d.force_n[i];
    const b = bandFor(f, bands);
    if (!b) continue;
    const dt = i + 1 < n ? ref.timestamps_s[i + 1] - ref.timestamps_s[i] : i > 0 ? ref.timestamps_s[i] - ref.timestamps_s[i - 1] : 0;
    out[b] += dt;
  }
  return out;
}
