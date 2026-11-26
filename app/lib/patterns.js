/**
 * Shared vocabulary for the search-pattern analysis (api/patterns.py):
 * region names and colours, pattern labels, heading convention.
 *
 * Region colours encode the region *kind* (centre and four quadrants) and
 * are taken from the Okabe-Ito colour-blind-safe set (Okabe & Ito 2008);
 * the breast is shown by row or label, never by colour.
 */

export const REGION_KINDS = ['centre', 'upper_outer', 'upper_inner', 'lower_outer', 'lower_inner', 'under'];
export const PERIPHERY = 'periphery';

export const KIND_COLORS = {
  centre: '#0072B2',
  upper_outer: '#E69F00',
  upper_inner: '#CC79A7',
  lower_outer: '#009E73',
  lower_inner: '#D55E00',
  under: '#b26bd6',
  periphery: '#8b93a1',
};

export const KIND_LABEL = { centre: 'centre', upper_outer: 'upper outer', upper_inner: 'upper inner', lower_outer: 'lower outer', lower_inner: 'lower inner', under: 'under the breast', periphery: 'periphery' };

/** Breast keys of the backend and how they are presented (assumption noted in the API's notes). */
export const BREAST_LABEL = { pos_z: 'left breast (z+)', neg_z: 'right breast (z−)' };

export const PATTERN_COLORS = { strip: '#0072B2', circular: '#E69F00', radial: '#CC79A7', mixed: '#8b93a1', 'too short': '#c3c8d1' };
export const PATTERN_LABEL = { strip: 'strip (lawn-mower)', circular: 'concentric circles', radial: 'radial (wedge)', mixed: 'mixed', 'too short': 'too short to tell' };

/** Split "pos_z:upper_outer" into its parts; periphery has no breast. */
export function splitRegion(region) {
  if (region === PERIPHERY) return { breast: null, kind: PERIPHERY };
  const [breast, kind] = region.split(':');
  return { breast, kind };
}

export function regionColor(region) {
  return KIND_COLORS[splitRegion(region).kind] || KIND_COLORS.periphery;
}

/** Short label such as "L·UO" for "pos_z:upper_outer", "P" for periphery. */
export function shortRegion(region) {
  const { breast, kind } = splitRegion(region);
  if (!breast) return 'P';
  const k = { centre: 'C', upper_outer: 'UO', upper_inner: 'UI', lower_outer: 'LO', lower_inner: 'LI', under: 'U' }[kind] || '?';
  return `${breast === 'pos_z' ? 'L' : 'R'}·${k}`;
}

export function longRegion(region) {
  const { breast, kind } = splitRegion(region);
  if (!breast) return 'periphery';
  return `${breast === 'pos_z' ? 'left' : 'right'} ${KIND_LABEL[kind] || kind}`;
}

/**
 * Heading convention of the backend: 0° = towards +z (right of the top view),
 * 90° = towards the feet, ±180° = towards −z, −90° = towards the head.
 * Labels for a clockwise polar axis starting at the right.
 */
export const HEADING_TICKS = { tickvals: [0, 90, 180, 270], ticktext: ['+z (right)', 'feet', '−z (left)', 'head'] };

/** Bin centres (0..360, clockwise) from the backend's -180..180 bin edges. */
export function roseTheta(binEdges) {
  const out = [];
  for (let i = 0; i + 1 < binEdges.length; i += 1) {
    const c = (binEdges[i] + binEdges[i + 1]) / 2;
    out.push(((c % 360) + 360) % 360);
  }
  return out;
}

/** Deterministic categorical colour for a cluster index (Okabe-Ito order). */
export const CLUSTER_COLORS = ['#0072B2', '#E69F00', '#009E73', '#CC79A7', '#D55E00', '#56B4E9', '#F0E442', '#000000'];
export function clusterColor(i) {
  return CLUSTER_COLORS[i % CLUSTER_COLORS.length];
}
