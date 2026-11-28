// Small canvas charts: bars, scatter and a line. Each paint function returns the marks that can be
// hovered or clicked; components/common/ChartCanvas.tsx owns the canvas, tooltip and clicks.

/** Something on a chart that can be hovered or clicked: a circle around (x, y), or a rectangle if `box` is set. */
export interface Mark { id: string; x: number; y: number; r: number; tip: string; box?: { x0: number; y0: number; x1: number; y1: number } }
export interface Bar { id: string; label: string; value: number | null; colour: string }
export interface Dot { id: string; x: number; y: number; colour: string; label: string }

const INK = "#1f2328", SOFT = "#6b7480", GRID = "#e8ebef", FONT = "14px system-ui, -apple-system, sans-serif";

function niceTicks(lo: number, hi: number, count = 5): number[] {
  if (!(hi > lo)) { hi = lo + 1; }
  const raw = (hi - lo) / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => s >= raw)!;
  const out = [];
  for (let v = Math.floor(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  // the axis must reach past the largest value, or the tallest bars and dots are cut off
  if (out[out.length - 1] < hi - 1e-9) out.push(+(out[out.length - 1] + step).toFixed(10));
  return out;
}

function axisFrame(ctx: CanvasRenderingContext2D, left: number, top: number, w: number, h: number,
                   ticks: number[], scale: (v: number) => number, label: string, digits: number): void {
  ctx.strokeStyle = GRID; ctx.fillStyle = SOFT; ctx.lineWidth = 1; ctx.textAlign = "right"; ctx.textBaseline = "middle";
  for (const v of ticks) {
    const y = scale(v);
    ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(left + w, y); ctx.stroke();
    ctx.fillText(v.toFixed(digits), left - 6, y);
  }
  ctx.save(); ctx.translate(12, top + h / 2); ctx.rotate(-Math.PI / 2);
  ctx.textAlign = "center"; ctx.fillText(label, 0, 0); ctx.restore();
}

/** Vertical bars, one per examination, sorted by value. */
export function paintBars(ctx: CanvasRenderingContext2D, w: number, h: number, bars: Bar[], label: string,
                          digits: number, highlight: string | null, median: number | null): Mark[] {
  const left = 58, right = 10, top = 14, bottom = 42;
  const pw = w - left - right, ph = h - top - bottom;
  const values = bars.map((b) => b.value ?? 0);
  const ticks = niceTicks(Math.min(0, ...values), Math.max(...values, 1e-9));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const sy = (v: number) => top + ph - ((v - lo) / (hi - lo)) * ph;
  axisFrame(ctx, left, top, pw, ph, ticks, sy, label, digits);
  const slot = pw / Math.max(bars.length, 1), bw = Math.min(slot * 0.7, 46);
  const marks: Mark[] = [];
  bars.forEach((b, i) => {
    const cx = left + slot * (i + 0.5);
    ctx.globalAlpha = highlight && highlight !== b.id ? 0.45 : 1;
    ctx.fillStyle = b.colour;
    if (b.value != null) {
      const y0 = sy(Math.max(lo, 0)), y1 = sy(b.value);
      ctx.beginPath(); ctx.roundRect(cx - bw / 2, Math.min(y0, y1), bw, Math.max(Math.abs(y0 - y1), 1), 3); ctx.fill();
    }
    ctx.globalAlpha = 1;
    ctx.fillStyle = highlight === b.id ? INK : SOFT; ctx.textAlign = "center"; ctx.textBaseline = "top";
    ctx.font = highlight === b.id ? "bold " + FONT : FONT;
    ctx.save(); ctx.translate(cx, top + ph + 6); if (slot < 44) ctx.rotate(-Math.PI / 5); ctx.fillText(b.label, 0, 0); ctx.restore();
    ctx.font = FONT;
    // the whole column (bar, the space above it and its label) is clickable
    marks.push({ id: b.id, x: cx, y: b.value == null ? sy(0) : sy(b.value), r: 0,
                 box: { x0: cx - slot / 2, y0: top, x1: cx + slot / 2, y1: top + ph + bottom },
                 tip: `${b.label}: ${b.value == null ? "–" : b.value.toFixed(digits)}` });
  });
  if (median != null) {
    ctx.strokeStyle = INK; ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(left, sy(median)); ctx.lineTo(left + pw, sy(median)); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = INK; ctx.textAlign = "right"; ctx.textBaseline = "bottom";
    ctx.fillText(`median ${median.toFixed(digits)}`, left + pw, sy(median) - 2);
  }
  return marks;
}

/** Scatter plot with a name beside each point. */
export function paintScatter(ctx: CanvasRenderingContext2D, w: number, h: number, dots: Dot[],
                             xLabel: string, yLabel: string, highlight: string | null, digits = [1, 1]): Mark[] {
  const left = 58, right = 18, top = 14, bottom = 40;
  const pw = w - left - right, ph = h - top - bottom;
  const xs = dots.map((d) => d.x), ys = dots.map((d) => d.y);
  const pad = (a: number[]) => { const lo = Math.min(...a), hi = Math.max(...a), m = (hi - lo || 1) * 0.08; return [lo - m, hi + m]; };
  const [x0, x1] = pad(xs), [y0, y1] = pad(ys);
  const yt = niceTicks(y0, y1), xt = niceTicks(x0, x1);
  const ylo = Math.min(y0, yt[0]), yhi = Math.max(y1, yt[yt.length - 1]);
  const xlo = Math.min(x0, xt[0]), xhi = Math.max(x1, xt[xt.length - 1]);
  const sx = (v: number) => left + ((v - xlo) / (xhi - xlo)) * pw, sy = (v: number) => top + ph - ((v - ylo) / (yhi - ylo)) * ph;
  axisFrame(ctx, left, top, pw, ph, yt, sy, yLabel, digits[1]);
  ctx.textAlign = "center"; ctx.textBaseline = "top"; ctx.fillStyle = SOFT; ctx.strokeStyle = GRID;
  for (const v of xt) {
    ctx.beginPath(); ctx.moveTo(sx(v), top); ctx.lineTo(sx(v), top + ph); ctx.stroke();
    ctx.fillText(v.toFixed(digits[0]), sx(v), top + ph + 5);
  }
  ctx.fillText(xLabel, left + pw / 2, top + ph + 22);
  const marks: Mark[] = [];
  // labels avoid every dot and the labels already placed
  const placed = dots.map((d) => ({ x0: sx(d.x) - 8, y0: sy(d.y) - 8, x1: sx(d.x) + 8, y1: sy(d.y) + 8 }));
  const clear = (b: { x0: number; y0: number; x1: number; y1: number }) =>
    placed.every((p) => b.x1 < p.x0 || b.x0 > p.x1 || b.y1 < p.y0 || b.y0 > p.y1);
  for (const d of dots) {
    const px = sx(d.x), py = sy(d.y), on = highlight === d.id;
    ctx.beginPath(); ctx.arc(px, py, on ? 8 : 6, 0, 2 * Math.PI);
    ctx.fillStyle = d.colour; ctx.globalAlpha = highlight && !on ? 0.55 : 0.95; ctx.fill(); ctx.globalAlpha = 1;
    ctx.strokeStyle = on ? INK : "#fff"; ctx.lineWidth = on ? 2 : 1.5; ctx.stroke();
    ctx.fillStyle = on ? INK : SOFT; ctx.font = on ? "bold " + FONT : FONT;
    // the label goes to the right of the dot; when points coincide, the next label steps below, then above
    const tw = ctx.measureText(d.label).width, lh = 16;
    let lx = px + 9, ly = py;
    if (lx + tw > w - 4) lx = px - 9 - tw;
    for (const dy of [0, lh, -lh, 2 * lh, -2 * lh, 3 * lh]) {
      const box = { x0: lx, y0: py + dy - lh / 2, x1: lx + tw, y1: py + dy + lh / 2 };
      if (clear(box) || dy === 3 * lh) { ly = py + dy; placed.push(box); break; }
    }
    ctx.textAlign = "left"; ctx.textBaseline = "middle"; ctx.fillText(d.label, lx, ly);
    if (ly !== py) { ctx.strokeStyle = GRID; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(lx < px ? lx + tw + 2 : lx - 2, ly); ctx.stroke(); }
    ctx.font = FONT;
    marks.push({ id: d.id, x: px, y: py, r: 12, tip: `${d.label}: ${d.x.toFixed(digits[0])}, ${d.y.toFixed(digits[1])}` });
  }
  return marks;
}

/** A filled line, for example coverage over time, with optional vertical markers. */
export function paintLine(ctx: CanvasRenderingContext2D, w: number, h: number, t: number[], v: number[],
                          xMax: number, yMax: number, yLabel: string, colour: string,
                          markers: { time: number; colour: string; tip: string }[] = []): Mark[] {
  const left = 46, right = 10, top = 10, bottom = 28;
  const pw = w - left - right, ph = h - top - bottom;
  const sx = (x: number) => left + (x / Math.max(xMax, 1)) * pw, sy = (y: number) => top + ph - (y / yMax) * ph;
  axisFrame(ctx, left, top, pw, ph, niceTicks(0, yMax, 4), sy, yLabel, 0);
  ctx.fillStyle = SOFT; ctx.textAlign = "center"; ctx.textBaseline = "top";
  for (const x of niceTicks(0, xMax, 6)) ctx.fillText(`${Math.floor(x / 60)}:${String(Math.round(x % 60)).padStart(2, "0")}`, sx(x), top + ph + 5);
  const marks: Mark[] = [];
  for (const m of markers) {
    ctx.strokeStyle = m.colour; ctx.setLineDash([3, 3]); ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(sx(m.time), top); ctx.lineTo(sx(m.time), top + ph); ctx.stroke(); ctx.setLineDash([]);
    marks.push({ id: String(m.time), x: sx(m.time), y: top + 8, r: 10, tip: m.tip });
  }
  if (!t.length) return marks;
  ctx.beginPath(); ctx.moveTo(sx(t[0]), sy(0));
  t.forEach((x, i) => ctx.lineTo(sx(x), sy(v[i])));
  ctx.lineTo(sx(t[t.length - 1]), sy(0)); ctx.closePath();
  ctx.fillStyle = colour + "26"; ctx.fill();
  ctx.beginPath(); t.forEach((x, i) => (i ? ctx.lineTo(sx(x), sy(v[i])) : ctx.moveTo(sx(x), sy(v[i]))));
  ctx.strokeStyle = colour; ctx.lineWidth = 2; ctx.stroke();
  return marks;
}

export const GROUP_COLOURS = ["#2f6fb5", "#e07b39", "#2e9d6b", "#a0469c", "#c9a227"];

/** The mark under a point: inside its box, or the nearest circle that contains it. */
export function markAt(marks: Mark[], x: number, y: number): Mark | null {
  let best: Mark | null = null, bestD = Infinity;
  for (const m of marks) {
    if (m.box) {
      if (x >= m.box.x0 && x <= m.box.x1 && y >= m.box.y0 && y <= m.box.y1) return m;
      continue;
    }
    const d = Math.hypot(m.x - x, m.y - y);
    if (d <= m.r && d < bestD) { best = m; bestD = d; }
  }
  return best;
}

/* ---------- Compare tab: charts from Carla's prototype, drawn on canvas ---------- */

export interface PatternPress { x: number; z: number; colour: string; hand: number; t: number }
export interface PatternInput {
  paths: { x: number[]; z: number[]; colour: string }[];  // faint finger paths
  presses: PatternPress[];                                 // in order
  breasts: { cx: number; cz: number; radius: number }[];
  navel: [number, number];                                 // [x, z]
  view: { x0: number; x1: number; z0: number; z1: number }; // same for every tile, so patterns compare at one scale
}

/** One examination's search pattern from above (head at the top): paths, presses in order, breast outlines, navel. */
export function paintPattern(ctx: CanvasRenderingContext2D, w: number, h: number, p: PatternInput): Mark[] {
  const { x0, x1, z0, z1 } = p.view;
  const scale = Math.min(w / (z1 - z0), h / (x1 - x0));
  const ox = (w - (z1 - z0) * scale) / 2, oy = (h - (x1 - x0) * scale) / 2;
  const sx = (z: number) => ox + (z - z0) * scale, sy = (x: number) => oy + (x - x0) * scale;
  ctx.strokeStyle = "#c9d0d9"; ctx.setLineDash([3, 3]); ctx.lineWidth = 1;
  for (const b of p.breasts) { ctx.beginPath(); ctx.arc(sx(b.cz), sy(b.cx), b.radius * scale, 0, 2 * Math.PI); ctx.stroke(); }
  ctx.setLineDash([]);
  for (const path of p.paths) {
    ctx.strokeStyle = path.colour; ctx.globalAlpha = 0.18; ctx.beginPath();
    path.x.forEach((x, i) => (i ? ctx.lineTo(sx(path.z[i]), sy(x)) : ctx.moveTo(sx(path.z[i]), sy(x))));
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
  ctx.strokeStyle = "#9aa1ab"; ctx.setLineDash([1.5, 2.5]); ctx.beginPath();
  p.presses.forEach((q, i) => (i ? ctx.lineTo(sx(q.z), sy(q.x)) : ctx.moveTo(sx(q.z), sy(q.x))));
  ctx.stroke(); ctx.setLineDash([]);
  const r = p.presses.length > 120 ? 2.6 : 3.4;
  const marks: Mark[] = [];
  p.presses.forEach((q, i) => {
    const x = sx(q.z), y = sy(q.x);
    ctx.fillStyle = q.colour; ctx.strokeStyle = "#fff"; ctx.lineWidth = 0.6;
    ctx.beginPath();
    if (q.hand === 2) ctx.rect(x - r, y - r, 2 * r, 2 * r); else ctx.arc(x, y, r, 0, 2 * Math.PI);
    ctx.fill(); ctx.stroke();
    marks.push({ id: String(i), x, y, r: r + 3, tip: `press ${i + 1} at ${q.t.toFixed(0)} s (${q.hand === 2 ? "right" : "left"} finger)` });
  });
  const [nx, nz] = p.navel;
  ctx.strokeStyle = "#5f6b7a"; ctx.lineWidth = 1.5; ctx.beginPath();
  ctx.moveTo(sx(nz) - 4, sy(nx) - 4); ctx.lineTo(sx(nz) + 4, sy(nx) + 4);
  ctx.moveTo(sx(nz) + 4, sy(nx) - 4); ctx.lineTo(sx(nz) - 4, sy(nx) + 4); ctx.stroke();
  return marks;
}

export interface BoxItem { id: string; values: number[] }
export interface Band { low: number; high: number; colour: string }

function quantile(sorted: number[], q: number): number {
  const i = (sorted.length - 1) * q, lo = Math.floor(i), hi = Math.ceil(i);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (i - lo);
}

/** Force during contact per examination as box plots (box = middle half, whiskers = 1.5 × box), pressure bands behind. */
export function paintBoxes(ctx: CanvasRenderingContext2D, w: number, h: number, items: BoxItem[], bands: Band[],
                           unit: string, highlight: string | null): Mark[] {
  const left = 52, right = 10, top = 10;
  const pw = w - left - right, slot = pw / Math.max(items.length, 1);
  const tilted = slot < 44, bottom = tilted ? 42 : 30;      // many examinations: the names lean, as in the bar chart
  const ph = h - top - bottom;
  const all = items.flatMap((b) => b.values);
  const hi = Math.min(Math.max(...all, 1), 6) * 1.05;
  const ticks = niceTicks(0, hi);
  const top_ = ticks[ticks.length - 1];
  const sy = (v: number) => top + ph - (Math.min(v, top_) / top_) * ph;
  for (const b of bands) {
    if (b.low >= top_) continue;
    ctx.fillStyle = b.colour; ctx.globalAlpha = 0.1;
    ctx.fillRect(left, sy(Math.min(b.high, top_)), pw, sy(b.low) - sy(Math.min(b.high, top_)));
  }
  ctx.globalAlpha = 1;
  axisFrame(ctx, left, top, pw, ph, ticks, sy, unit, 1);
  const bw = Math.min(34, slot * 0.5);
  const marks: Mark[] = [];
  items.forEach((b, i) => {
    const cx = left + slot * (i + 0.5);
    ctx.fillStyle = INK; ctx.textAlign = "center"; ctx.textBaseline = "top"; ctx.font = FONT;
    ctx.save(); ctx.translate(cx, top + ph + 6); if (tilted) ctx.rotate(-Math.PI / 5); ctx.fillText(b.id, 0, 0); ctx.restore();
    if (!b.values.length) return;
    const s = [...b.values].sort((p, q) => p - q);
    const q1 = quantile(s, 0.25), q2 = quantile(s, 0.5), q3 = quantile(s, 0.75), iqr = q3 - q1;
    const lo = s.find((v) => v >= q1 - 1.5 * iqr) ?? s[0], up = [...s].reverse().find((v) => v <= q3 + 1.5 * iqr) ?? s[s.length - 1];
    const on = b.id === highlight;
    ctx.strokeStyle = on ? "#24578f" : "#2f6fb5"; ctx.lineWidth = on ? 2.2 : 1.5;
    ctx.beginPath(); ctx.moveTo(cx, sy(lo)); ctx.lineTo(cx, sy(q1)); ctx.moveTo(cx, sy(q3)); ctx.lineTo(cx, sy(up));
    ctx.moveTo(cx - bw / 4, sy(lo)); ctx.lineTo(cx + bw / 4, sy(lo)); ctx.moveTo(cx - bw / 4, sy(up)); ctx.lineTo(cx + bw / 4, sy(up)); ctx.stroke();
    ctx.fillStyle = on ? "rgba(47,111,181,0.28)" : "rgba(47,111,181,0.14)";
    ctx.fillRect(cx - bw / 2, sy(q3), bw, sy(q1) - sy(q3)); ctx.strokeRect(cx - bw / 2, sy(q3), bw, sy(q1) - sy(q3));
    ctx.lineWidth = 2.4; ctx.beginPath(); ctx.moveTo(cx - bw / 2, sy(q2)); ctx.lineTo(cx + bw / 2, sy(q2)); ctx.stroke();
    marks.push({ id: b.id, x: cx, y: sy(q3), r: 0, box: { x0: cx - slot / 2, y0: top, x1: cx + slot / 2, y1: top + ph + bottom },
      tip: `${b.id}: median ${q2.toFixed(2)} ${unit}, middle half ${q1.toFixed(2)}–${q3.toFixed(2)}` });
  });
  return marks;
}

/** Share of contact time at each pressure, one stacked horizontal bar per examination. */
export function paintShares(ctx: CanvasRenderingContext2D, w: number, h: number,
                            rows: { id: string; shares: number[] }[], colours: string[], names: string[]): Mark[] {
  const left = 52, right = 10, top = 6, bottom = 22;
  const pw = w - left - right, rh = Math.min(34, (h - top - bottom) / Math.max(rows.length, 1));
  const marks: Mark[] = [];
  ctx.font = FONT; ctx.textBaseline = "middle";
  rows.forEach((r, i) => {
    const y = top + i * rh, total = r.shares.reduce((a, b) => a + b, 0) || 1;
    ctx.fillStyle = INK; ctx.textAlign = "right"; ctx.fillText(r.id, left - 6, y + rh / 2);
    let x = left;
    r.shares.forEach((v, k) => {
      const bw = (v / total) * pw;
      ctx.fillStyle = colours[k]; ctx.fillRect(x, y + 3, bw, rh - 6);
      if (bw > 26) { ctx.fillStyle = k === 0 ? "#183a1f" : "#fff"; ctx.textAlign = "center"; ctx.fillText(`${Math.round((100 * v) / total)}%`, x + bw / 2, y + rh / 2); }
      x += bw;
    });
    marks.push({ id: r.id, x: left, y, r: 0, box: { x0: left, y0: y, x1: left + pw, y1: y + rh },
      tip: `${r.id}: ` + names.map((n, k) => `${n} ${Math.round((100 * r.shares[k]) / total)}%`).join(", ") });
  });
  ctx.fillStyle = SOFT; ctx.textAlign = "left";
  ctx.fillText("share of contact time", left, top + rows.length * rh + 12);
  return marks;
}

/** One dot per examination in a column per group, with the group mean as a bar. */
export function paintGroupDots(ctx: CanvasRenderingContext2D, w: number, h: number,
                               groups: { name: string; colour: string; dots: { id: string; value: number }[] }[],
                               label: string, digits: number, highlight: string | null): Mark[] {
  const left = 58, right = 10, top = 12, bottom = 30;
  const pw = w - left - right, ph = h - top - bottom;
  const values = groups.flatMap((g) => g.dots.map((d) => d.value));
  const ticks = niceTicks(Math.min(0, ...values), Math.max(...values, 1e-9));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const sy = (v: number) => top + ph - ((v - lo) / (hi - lo)) * ph;
  axisFrame(ctx, left, top, pw, ph, ticks, sy, label, digits);
  const slot = pw / Math.max(groups.length, 1);
  const marks: Mark[] = [];
  groups.forEach((g, gi) => {
    const cx = left + slot * (gi + 0.5);
    ctx.fillStyle = INK; ctx.textAlign = "center"; ctx.textBaseline = "top"; ctx.font = FONT;
    ctx.fillText(`${g.name} (${g.dots.length})`, cx, top + ph + 8);
    g.dots.forEach((d, k) => {
      const jitter = ((k * 37) % 11) / 10 - 0.5, x = cx + jitter * Math.min(slot * 0.5, 60), y = sy(d.value);
      const on = d.id === highlight;
      ctx.fillStyle = g.colour; ctx.strokeStyle = on ? INK : "#fff"; ctx.lineWidth = on ? 2 : 1;
      ctx.beginPath(); ctx.arc(x, y, on ? 6 : 5, 0, 2 * Math.PI); ctx.fill(); ctx.stroke();
      marks.push({ id: d.id, x, y, r: 8, tip: `${d.id}: ${d.value.toFixed(digits)}` });
    });
    if (g.dots.length) {
      const mean = g.dots.reduce((a, d) => a + d.value, 0) / g.dots.length;
      ctx.strokeStyle = INK; ctx.lineWidth = 2.5; ctx.beginPath();
      ctx.moveTo(cx - Math.min(slot * 0.32, 40), sy(mean)); ctx.lineTo(cx + Math.min(slot * 0.32, 40), sy(mean)); ctx.stroke();
      ctx.fillStyle = SOFT; ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.fillText(`mean ${mean.toFixed(digits)}`, cx + Math.min(slot * 0.32, 40) + 6, sy(mean));
    }
  });
  return marks;
}
