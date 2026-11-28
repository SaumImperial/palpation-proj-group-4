// Stroke types drawn three ways: example pieces of movement, an examiner's mix as a bar, and the zone map.

import { useEffect, useRef } from "react";
import type { Dataset, Strokes, StrokeType } from "../../lib/api";

export const STROKE_COLOURS = ["#2f6fb5", "#e07b39", "#8c6bb1", "#c0392b", "#2e9d6b", "#c9a227"];
export const strokeColour = (id: number) => STROKE_COLOURS[id % STROKE_COLOURS.length];

function useCanvas(w: number, h: number, paint: (ctx: CanvasRenderingContext2D) => void, deps: unknown[]) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = ref.current!, ratio = window.devicePixelRatio || 1;
    c.width = w * ratio; c.height = h * ratio;
    const ctx = c.getContext("2d")!;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, w, h);
    paint(ctx);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return <canvas ref={ref} style={{ width: w, height: h }} />;
}

/** Example pieces of one stroke type, to scale: the box is 80 mm across, head at the top, outer side to the right. */
export function StrokeTile({ t }: { t: StrokeType }) {
  const size = 120, scale = size / 80;
  const canvas = useCanvas(size, size, (ctx) => {
    ctx.strokeStyle = "#e3e7ec"; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(size / 2, 0); ctx.lineTo(size / 2, size); ctx.moveTo(0, size / 2); ctx.lineTo(size, size / 2); ctx.stroke();
    t.examples.forEach((ex, i) => {
      ctx.strokeStyle = strokeColour(t.id); ctx.globalAlpha = i === 0 ? 1 : 0.3; ctx.lineWidth = i === 0 ? 2.2 : 1.2;
      ctx.beginPath();
      ex.u.forEach((u, j) => { const px = size / 2 + ex.v[j] * scale, py = size / 2 + u * scale; if (j) ctx.lineTo(px, py); else ctx.moveTo(px, py); });
      ctx.stroke();
      if (i === 0 && ex.u.length) {
        ctx.fillStyle = strokeColour(t.id); ctx.beginPath(); ctx.arc(size / 2 + ex.v[0] * scale, size / 2 + ex.u[0] * scale, 3, 0, 2 * Math.PI); ctx.fill();
      }
    });
    ctx.globalAlpha = 1;
  }, [t]);
  return (
    <div className="stroke-tile">
      {canvas}
      <b>{t.name}</b>
      <span className="share" style={{ color: strokeColour(t.id) }}>{t.share_pct.toFixed(0)}% of pieces</span>
      <small>{t.length_mm.toFixed(0)} mm travel, {t.turns.toFixed(1)} turns, {t.force.toFixed(2)} N</small>
    </div>
  );
}

/** One examiner's mix of stroke types as a stacked bar. */
export function MixBar({ mix, types }: { mix?: Record<string, number>; types: StrokeType[] }) {
  return (
    <div className="mix-bar">
      {types.map((t) => {
        const pct = mix?.[String(t.id)] ?? 0;
        return pct > 0 ? <i key={t.id} style={{ width: `${pct}%`, background: strokeColour(t.id) }} title={`${t.name}: ${pct.toFixed(0)}%`} /> : null;
      })}
    </div>
  );
}

/** Both breasts from above, each zone coloured by its most used stroke type; stronger colour = more agreement. */
export function ZoneMap({ dataset, strokes }: { dataset: Dataset; strokes: Strokes }) {
  const w = 420, h = 230;
  return useCanvas(w, h, (ctx) => {
    const b = dataset.breasts;
    const xs = b.flatMap((k) => [k.cx - k.radius, k.cx + k.radius]), zs = b.flatMap((k) => [k.cz - k.radius, k.cz + k.radius]);
    const x0 = Math.min(...xs) - 26, z0 = Math.min(...zs) - 10;
    const scale = Math.min(w / (Math.max(...zs) + 10 - z0), h / (Math.max(...xs) + 10 - x0));
    const sx = (z: number) => (z - z0) * scale, sy = (x: number) => (x - x0) * scale;
    const zone = (2 * b[0].radius * 1.15) / 3;
    for (const zn of strokes.zones) {
      const strength = Math.max(0.15, Math.min(1, (zn.agreement_pct - 20) / 60));
      ctx.globalAlpha = strength; ctx.fillStyle = strokeColour(zn.top_type);
      ctx.beginPath(); ctx.arc(sx(zn.z), sy(zn.x), zone * scale * 0.45, 0, 2 * Math.PI); ctx.fill();
      ctx.globalAlpha = 1; ctx.fillStyle = strength > 0.55 ? "#fff" : "#1f2328";
      ctx.font = "bold 11px system-ui"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(`${zn.agreement_pct.toFixed(0)}%`, sx(zn.z), sy(zn.x));
    }
    ctx.strokeStyle = "#5b6470"; ctx.lineWidth = 1.2;
    for (const k of b) { ctx.beginPath(); ctx.arc(sx(k.cz), sy(k.cx), k.radius * scale, 0, 2 * Math.PI); ctx.stroke(); }
    ctx.fillStyle = "#5b6470"; ctx.font = "11px system-ui";
    for (const k of b) ctx.fillText(k.label, sx(k.cz), sy(k.cx - k.radius) - 10);
  }, [dataset, strokes]);
}
