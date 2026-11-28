// Draws pressure against time with light / medium / deep bands and a moving cursor.
// components/common/PressurePlot.tsx owns the canvas, sizing and clicks.

import { Exam, Settings } from "../api";
import { HANDS } from "../timeline";

export const PLOT_PAD = { left: 46, right: 10, top: 8, bottom: 36 };

export class PressurePainter {
  private exam: Exam | null = null;
  private settings: Settings | null = null;
  private background: HTMLCanvasElement | null = null;     // everything except the cursor
  private time = 0;

  constructor(private canvas: HTMLCanvasElement) {}

  /** Time (s) at a horizontal position in CSS pixels from the canvas's left edge. */
  timeAt(x: number): number {
    const f = (x - PLOT_PAD.left) / (this.canvas.clientWidth - PLOT_PAD.left - PLOT_PAD.right);
    return Math.min(Math.max(f, 0), 1) * this.span();
  }

  resized(): void { this.background = null; this.draw(); }

  setExam(exam: Exam | null, settings: Settings): void {
    if (exam === this.exam && settings === this.settings) return;
    this.exam = exam; this.settings = settings; this.background = null;
  }

  setTime(t: number): void { this.time = t; this.draw(); }

  private span(): number { return Math.max(this.exam?.duration ?? 1, 1); }

  private drawBackground(w: number, h: number, ratio: number): HTMLCanvasElement {
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(w * ratio); canvas.height = Math.round(h * ratio);
    const ctx = canvas.getContext("2d")!;
    ctx.scale(ratio, ratio);
    const s = this.settings!, exam = this.exam;
    const pw = w - PLOT_PAD.left - PLOT_PAD.right, ph = h - PLOT_PAD.top - PLOT_PAD.bottom;
    const px = (t: number) => PLOT_PAD.left + (t / this.span()) * pw;
    const py = (f: number) => PLOT_PAD.top + (1 - Math.min(Math.max(f, 0), s.forceAxisMax) / s.forceAxisMax) * ph;

    ctx.font = "14px system-ui, sans-serif";
    const bands: [string, number, number][] = [["light", s.contactForce, s.lightMax],
      ["medium", s.lightMax, s.mediumMax], ["deep", s.mediumMax, s.forceAxisMax]];
    for (const [name, lo, hi] of bands) {
      ctx.globalAlpha = 0.18; ctx.fillStyle = s.levelColours[name];
      ctx.fillRect(PLOT_PAD.left, py(hi), pw, py(lo) - py(hi));
      ctx.globalAlpha = 1; ctx.fillStyle = "#555"; ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.fillText(name, PLOT_PAD.left + 5, (py(lo) + py(hi)) / 2);
    }
    ctx.strokeStyle = "#999"; ctx.lineWidth = 1;
    ctx.strokeRect(PLOT_PAD.left + 0.5, PLOT_PAD.top + 0.5, pw, ph);
    ctx.fillStyle = "#555"; ctx.textAlign = "right";
    for (let f = 0; f <= s.forceAxisMax + 1e-9; f += 0.5) ctx.fillText(f.toFixed(1), PLOT_PAD.left - 5, py(f));
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    const step = [5, 10, 20, 30, 60, 120].find((v) => this.span() / v <= 10) ?? 300;
    for (let t = 0; t <= this.span(); t += step) ctx.fillText(String(t), px(t), PLOT_PAD.top + ph + 4);
    ctx.fillText(`Time (s)   ·   pressure in ${s.forceUnit}`, PLOT_PAD.left + pw / 2, h - 15);
    if (!exam) return canvas;

    for (const h of HANDS) {
      const t = exam.samples.t, f = exam.samples[`f${h}`];
      ctx.strokeStyle = s.handColours[String(h)]; ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (let i = 0; i < t.length; i++) i ? ctx.lineTo(px(t[i]), py(f[i])) : ctx.moveTo(px(t[i]), py(f[i]));
      ctx.stroke();
    }
    ctx.setLineDash([4, 3]); ctx.strokeStyle = "#777"; ctx.fillStyle = "#444"; ctx.textAlign = "left";
    for (const phase of exam.phases) {
      ctx.beginPath(); ctx.moveTo(px(phase.start), PLOT_PAD.top); ctx.lineTo(px(phase.start), PLOT_PAD.top + ph); ctx.stroke();
      ctx.fillText(phase.label, px(phase.start) + 4, PLOT_PAD.top + 3);
    }
    return canvas;
  }

  draw(): void {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight, ratio = window.devicePixelRatio || 1;
    if (!w || !h || !this.settings) return;
    if (this.canvas.width !== Math.round(w * ratio) || this.canvas.height !== Math.round(h * ratio)) {
      this.canvas.width = Math.round(w * ratio); this.canvas.height = Math.round(h * ratio);
      this.background = null;
    }
    this.background ??= this.drawBackground(w, h, ratio);
    const ctx = this.canvas.getContext("2d")!;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    ctx.drawImage(this.background, 0, 0);
    if (!this.exam) return;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const x = PLOT_PAD.left + (this.time / this.span()) * (w - PLOT_PAD.left - PLOT_PAD.right);
    ctx.strokeStyle = "#111"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(x, PLOT_PAD.top); ctx.lineTo(x, h - PLOT_PAD.bottom); ctx.stroke();
  }
}
