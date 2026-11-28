// Draws one frame of the pressure pad under the model as a small top-down picture, in the same
// orientation as the 2D view (screen x = z across the chest, screen y = x with the head at the top),
// with the breast circles and the fingertips drawn over it for orientation.
// components/common/PadPanel.tsx owns the canvas, sizing and the frames.

import type { Breast, PadInfo, Settings } from "../api";
import { cellCanvas, paintPad, rgb } from "../colours";

export const PAD_PAD = 6;    // margin around the pad picture, in CSS pixels
const FONT = "14px system-ui, sans-serif";

export interface PadFinger { hand: number; x: number; z: number; touching: boolean }

/** How the pad's rectangle (mm) maps onto a canvas of w × h CSS pixels, keeping its shape and centred. */
export function fitPad(pad: Pick<PadInfo, "rows" | "cols" | "pitch">, w: number, h: number, margin = PAD_PAD) {
  const width = pad.cols * pad.pitch, height = pad.rows * pad.pitch;
  const scale = Math.max(Math.min((w - 2 * margin) / width, (h - 2 * margin) / height), 1e-6);
  return { scale, ox: (w - width * scale) / 2, oy: (h - height * scale) / 2, width: width * scale, height: height * scale };
}

/** The frame on screen at time `t`: the last sample at or before it (the first frame before the recording starts). */
export function frameIndexAt(times: ArrayLike<number>, t: number): number {
  let lo = 0, hi = times.length;      // first index with times[i] > t
  while (lo < hi) { const mid = (lo + hi) >> 1; if (times[mid] <= t) lo = mid + 1; else hi = mid; }
  return Math.max(lo - 1, 0);
}

export class PadPainter {
  private frames: Uint8Array | null = null;
  private times: ArrayLike<number> = [];
  private pad: PadInfo | null = null;
  private breasts: Breast[] = [];
  private settings: Settings | null = null;
  private layer: ReturnType<typeof cellCanvas> | null = null;
  private layerIndex = -1;
  private index = 0;
  fingers: PadFinger[] = [];

  constructor(private canvas: HTMLCanvasElement) {}

  setScene(pad: PadInfo, breasts: Breast[], settings: Settings): void {
    if (pad !== this.pad) { this.layer = cellCanvas({ nx: pad.rows, nz: pad.cols }); this.layerIndex = -1; }
    this.pad = pad; this.breasts = breasts; this.settings = settings;
  }

  setFrames(frames: Uint8Array | null, times: ArrayLike<number>): void {
    if (frames === this.frames && times === this.times) return;
    this.frames = frames; this.times = times; this.layerIndex = -1;
  }

  setTime(t: number): void { this.index = frameIndexAt(this.times, t); }

  draw(): void {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight, ratio = window.devicePixelRatio || 1;
    const p = this.pad, s = this.settings, layer = this.layer;
    if (!w || !h || !p || !s || !layer) return;
    if (this.canvas.width !== Math.round(w * ratio) || this.canvas.height !== Math.round(h * ratio)) {
      this.canvas.width = Math.round(w * ratio); this.canvas.height = Math.round(h * ratio);
    }
    const ctx = this.canvas.getContext("2d")!;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const fit = fitPad(p, w, h);
    const sx = (z: number) => fit.ox + (z - p.z0) * fit.scale, sy = (x: number) => fit.oy + (x - p.x0) * fit.scale;

    // the pad itself
    ctx.fillStyle = "#f4f6f9";
    ctx.fillRect(fit.ox, fit.oy, fit.width, fit.height);
    if (this.frames) {
      const size = p.rows * p.cols;
      if (this.layerIndex !== this.index) {
        const frame = this.frames.subarray(this.index * size, (this.index + 1) * size);
        paintPad(layer.image, frame, rgb(s.padColours[0]), rgb(s.padColours[1]), s.padDisplayMax);
        layer.ctx.putImageData(layer.image, 0, 0);
        this.layerIndex = this.index;
      }
      ctx.drawImage(layer.canvas, fit.ox, fit.oy, fit.width, fit.height);
    }
    ctx.strokeStyle = "#c9d1dc"; ctx.lineWidth = 1;
    ctx.strokeRect(fit.ox + 0.5, fit.oy + 0.5, fit.width - 1, fit.height - 1);

    // the breasts, so the picture can be read against the model
    ctx.setLineDash([4, 3]); ctx.strokeStyle = "#7d8794";
    for (const b of this.breasts) {
      ctx.beginPath(); ctx.arc(sx(b.cz), sy(b.cx), b.radius * fit.scale, 0, 2 * Math.PI); ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.font = FONT; ctx.fillStyle = "#5f6b7a"; ctx.textBaseline = "top"; ctx.textAlign = "center";
    ctx.fillText("head", fit.ox + fit.width / 2, fit.oy + 3);

    // the fingertips right now
    for (const f of this.fingers) {
      const x = sx(f.z), y = sy(f.x), r = f.touching ? 6 : 4;
      ctx.fillStyle = s.handColours[String(f.hand)]; ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.5;
      ctx.beginPath();
      if (f.hand === 2) ctx.rect(x - r, y - r, 2 * r, 2 * r); else ctx.arc(x, y, r, 0, 2 * Math.PI);
      ctx.fill(); ctx.stroke();
    }
  }
}
