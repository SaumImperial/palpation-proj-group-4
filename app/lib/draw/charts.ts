// Small canvas charts: bars, scatter and a line. Each paint function returns the marks that can be
// hovered or clicked; components/common/ChartCanvas.tsx owns the canvas, tooltip and clicks.

/** Something on a chart that can be hovered or clicked: a circle around (x, y), or a rectangle if `box` is set. */
export interface Mark { id: string; x: number; y: number; r: number; tip: string; box?: { x0: number; y0: number; x1: number; y1: number } }
export interface Bar { id: string; label: string; value: number | null; colour: string }
export interface Dot { id: string; x: number; y: number; colour: string; label: string }

const INK = "#1f2328", SOFT = "#6b7480", GRID = "#e8ebef", FONT = "11px system-ui, -apple-system, sans-serif";

function niceTicks(lo: number, hi: number, count = 5): number[] {
  if (!(hi > lo)) { hi = lo + 1; }
  const raw = (hi - lo) / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => s >= raw)!;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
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
  for (const d of dots) {
    const px = sx(d.x), py = sy(d.y), on = highlight === d.id;
    ctx.beginPath(); ctx.arc(px, py, on ? 8 : 6, 0, 2 * Math.PI);
    ctx.fillStyle = d.colour; ctx.globalAlpha = highlight && !on ? 0.55 : 0.95; ctx.fill(); ctx.globalAlpha = 1;
    ctx.strokeStyle = on ? INK : "#fff"; ctx.lineWidth = on ? 2 : 1.5; ctx.stroke();
    ctx.fillStyle = on ? INK : SOFT; ctx.font = on ? "bold " + FONT : FONT;
    ctx.textAlign = "left"; ctx.textBaseline = "middle"; ctx.fillText(d.label, px + 9, py);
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
