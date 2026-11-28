// Canvas painters for the Paths tab: the examination timeline and the direction rose.
// Like charts.ts, each returns the marks that can be hovered or clicked.

import type { Breast, PatternPart, Visit } from "../api";
import { GROUP_COLOURS, Mark } from "./charts";

const INK = "#1f2328", SOFT = "#6b7480", GRID = "#e8ebef", FONT = "14px system-ui, -apple-system, sans-serif";

/** One colour per kind of region; the breast is told apart by the label. "Under" is magenta so it is
 *  never mistaken for the greens that mean palpated, light pressure or the third group / motif. */
export const REGION_COLOURS: Record<string, string> = {
  centre: "#7b1fa2", upper_outer: "#2f6fb5", upper_inner: "#7fb0e0",
  lower_outer: "#e07b39", lower_inner: "#f2b483", under: "#c71585", periphery: "#b8bfc8",
};
/** Under the lifted breast (estimate), everywhere in the app. */
export const UNDER_COLOUR = REGION_COLOURS.under;
const QUADRANT_WORDS: Record<string, string> = {
  centre: "centre", upper_outer: "upper outer", upper_inner: "upper inner",
  lower_outer: "lower outer", lower_inner: "lower inner", under: "under the breast",
};
/** The search pattern labels (api/analysis/patterns.py) in words. */
export const PATTERN_WORDS: Record<string, string> = {
  strip: "Strip (rows up and down)", circular: "Circular (round the breast)", radial: "Radial (spokes from the centre)",
  mixed: "Mixed (no single pattern)", "too short": "Too little contact to tell",
};
export const MOTIF_COLOURS = [...GROUP_COLOURS, "#5b6b7d", "#d1495b", "#00a6a6"];

export const regionKind = (region: string) => (region === "periphery" ? "periphery" : region.split(":")[1] ?? region);
export const regionColour = (region: string) => REGION_COLOURS[regionKind(region)] ?? "#999";

/** "negZ:upper_outer" -> "Right breast, upper outer". */
export function regionName(region: string, breasts: Breast[]): string {
  if (region === "periphery") return "Periphery (off both breasts)";
  const [key, kind] = region.split(":");
  const breast = breasts.find((b) => b.key === key)?.label ?? key;
  return `${breast}, ${QUADRANT_WORDS[kind] ?? kind}`;
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export interface TimelineInput {
  duration: number;
  episodes: PatternPart[];
  phases: PatternPart[];
  visits: Visit[];
  motifs: { tStart: number; tEnd: number; motif: number }[] | null;
  selected: string;                       // the part on show: "episode:2", "phase:early", ...
  breasts: Breast[];
}

/** Lanes over the examination's time: episodes, thirds, regions visited and (when known) motion motifs.
 *  Episode and third bars are clickable (their id is the part key). */
export function paintTimeline(ctx: CanvasRenderingContext2D, w: number, h: number, p: TimelineInput): Mark[] {
  const left = 74, right = 10, top = 6, bottom = 18;
  const lanes = ["Episodes", "Thirds", "Regions", ...(p.motifs ? ["Motifs"] : [])];
  const lh = (h - top - bottom) / lanes.length;
  const span = Math.max(p.duration, 1);
  const sx = (t: number) => left + (t / span) * (w - left - right);
  const marks: Mark[] = [];
  ctx.font = FONT;

  lanes.forEach((name, i) => {
    ctx.fillStyle = SOFT; ctx.textAlign = "right"; ctx.textBaseline = "middle";
    ctx.fillText(name, left - 8, top + lh * (i + 0.5));
  });
  const bar = (lane: number, a: number, b: number, colour: string, id: string, tip: string, text?: string) => {
    const x0 = sx(a), x1 = Math.max(sx(b), x0 + 1.5), y0 = top + lh * lane + 3, y1 = top + lh * (lane + 1) - 3;
    ctx.fillStyle = colour; ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    if (id === p.selected) { ctx.strokeStyle = INK; ctx.lineWidth = 2; ctx.strokeRect(x0 + 1, y0 + 1, x1 - x0 - 2, y1 - y0 - 2); }
    if (text && x1 - x0 > 16) {
      ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(text, (x0 + x1) / 2, (y0 + y1) / 2);
    }
    marks.push({ id, x: (x0 + x1) / 2, y: (y0 + y1) / 2, r: 0, tip, box: { x0, y0, x1, y1 } });
  };
  const breastLabel = (key: string | null) => p.breasts.find((b) => b.key === key)?.label ?? "both breasts";

  p.episodes.forEach((e) => bar(0, e.tStart, e.tEnd, e.breast === p.breasts[0]?.key ? "#5b8fc9" : "#8fb7e3",
    `episode:${e.index}`, `Episode ${e.index}: ${clock(e.tStart)}–${clock(e.tEnd)}, ${breastLabel(e.breast)}, ${e.pattern.label}`,
    String(e.index)));
  p.phases.forEach((ph, i) => bar(1, ph.tStart, ph.tEnd, ["#6c8db0", "#8aa6c4", "#a9bfd7"][i % 3],
    `phase:${ph.name}`, `${ph.name} third: ${clock(ph.tStart)}–${clock(ph.tEnd)}, ${ph.pattern.label}`, ph.name));
  p.visits.forEach((v) => bar(2, v.tStart, v.tEnd, regionColour(v.region), `visit:${v.tStart}`,
    `${regionName(v.region, p.breasts)}: ${clock(v.tStart)}–${clock(v.tEnd)}`));
  p.motifs?.forEach((m) => bar(3, m.tStart, m.tEnd, MOTIF_COLOURS[m.motif % MOTIF_COLOURS.length], `motif:${m.tStart}`,
    `Motif ${m.motif + 1}: ${clock(m.tStart)}–${clock(m.tEnd)}`));

  // time axis
  ctx.strokeStyle = GRID; ctx.fillStyle = SOFT; ctx.textAlign = "center"; ctx.textBaseline = "top"; ctx.lineWidth = 1;
  const step = [10, 15, 30, 60, 120, 300].find((s) => span / s <= 10) ?? 600;
  for (let t = 0; t <= span; t += step) {
    ctx.beginPath(); ctx.moveTo(sx(t), top); ctx.lineTo(sx(t), h - bottom); ctx.stroke();
    ctx.fillText(clock(t), sx(t), h - bottom + 3);
  }
  return marks;
}

/** Share of the path heading in each of 16 directions, drawn like the top view: head at the top,
 *  feet at the bottom, +z to the right. The line through the middle is the main axis of travel. */
export function paintRose(ctx: CanvasRenderingContext2D, w: number, h: number, edges: number[], shares: number[],
                          meanAxis: number | null, sides: [string, string]): Mark[] {
  const cx = w / 2, cy = h / 2, R = Math.min(w, h) / 2 - 22;
  const most = Math.max(...shares, 1e-9);
  ctx.strokeStyle = GRID; ctx.lineWidth = 1;
  for (const f of [0.25, 0.5, 0.75, 1]) { ctx.beginPath(); ctx.arc(cx, cy, R * f, 0, 2 * Math.PI); ctx.stroke(); }
  // heading a (degrees): 0 = towards +z (right), 90 = towards the feet (down): the canvas's own angle
  const marks: Mark[] = [];
  shares.forEach((share, i) => {
    const a0 = (edges[i] * Math.PI) / 180, a1 = (edges[i + 1] * Math.PI) / 180, r = R * Math.sqrt(share / most);
    ctx.fillStyle = "#2f6fb5"; ctx.globalAlpha = 0.75;
    ctx.beginPath(); ctx.moveTo(cx, cy); ctx.arc(cx, cy, r, a0, a1); ctx.closePath(); ctx.fill();
    ctx.globalAlpha = 1;
    const mid = (a0 + a1) / 2;
    marks.push({ id: `bin:${i}`, x: cx + Math.cos(mid) * Math.max(r, 12) * 0.7, y: cy + Math.sin(mid) * Math.max(r, 12) * 0.7,
                 r: 14, tip: `${Math.round(share * 100)}% of the path` });
  });
  if (meanAxis != null) {
    const a = (meanAxis * Math.PI) / 180;
    ctx.strokeStyle = INK; ctx.setLineDash([5, 4]); ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(cx - Math.cos(a) * R, cy - Math.sin(a) * R); ctx.lineTo(cx + Math.cos(a) * R, cy + Math.sin(a) * R);
    ctx.stroke(); ctx.setLineDash([]);
  }
  ctx.fillStyle = SOFT; ctx.font = FONT; ctx.textBaseline = "middle";
  ctx.textAlign = "center"; ctx.fillText("head", cx, cy - R - 11); ctx.fillText("feet", cx, cy + R + 11);
  ctx.textAlign = "left"; ctx.fillText(sides[0], 4, cy - 12);
  ctx.textAlign = "right"; ctx.fillText(sides[1], w - 4, cy - 12);
  return marks;
}
