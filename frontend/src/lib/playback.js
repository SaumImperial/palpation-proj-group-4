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

/** Smooth 0..1 skirt: 0 inside the finger core, 1 at the dent radius. */
export function dentSkirt(d) {
  let s = (d - FINGER_RADIUS_MM) / (DENT_RADIUS_MM - FINGER_RADIUS_MM);
  if (s <= 0) return 0;
  if (s >= 1) return 1;
  return s * s * (3 - 2 * s);
}

/** Fixed colours for the force bands: one hue, three steps, distinct from the finger colours and the palpated tint. */
export const BAND_COLORS = { light: '#e3b4d6', medium: '#b84f9a', deep: '#6a1a58' };
export const BAND_ORDER = ['light', 'medium', 'deep'];

/** Name of the band a force falls in (bands ascending, [{band, low, high}]), or null below contact. */
export function bandFor(force, bands) {
  if (!bands || !bands.length) return null;
  for (const b of bands) {
    if (force >= b.low && (b.high == null || force < b.high)) return b.band;
  }
  return null;
}
