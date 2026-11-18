// Pressure against time with light / medium / deep bands and a moving cursor.

import { Exam, Settings } from "../api";
import { el } from "../dom";
import { HANDS } from "../timeline";

const PAD = { left: 46, right: 10, top: 8, bottom: 36 };

export class PressurePlot {
  readonly el = el("div", { class: "plot" });
  private canvas = el("canvas");
  private exam: Exam | null = null;
  private settings: Settings | null = null;
  private background: HTMLCanvasElement | null = null;     // everything except the cursor
  private time = 0;
  /** Called when the user clicks or drags on the plot. */
  onSeek: (t: number) => void = () => {};

  constructor() {
    this.el.append(this.canvas);
    new ResizeObserver(() => { this.background = null; this.draw(); }).observe(this.el);
    const seek = (e: PointerEvent) => {
      if (!this.exam) return;
      const box = this.canvas.getBoundingClientRect();
      const f = (e.clientX - box.left - PAD.left) / (box.width - PAD.left - PAD.right);
      this.onSeek(Math.min(Math.max(f, 0), 1) * this.span());
    };
    this.canvas.addEventListener("pointerdown", (e) => { this.canvas.setPointerCapture(e.pointerId); seek(e); });
    this.canvas.addEventListener("pointermove", (e) => { if (e.buttons & 1) seek(e); });
  }

  setExam(exam: Exam | null, settings: Settings): void {
    this.exam = exam; this.settings = settings; this.background = null; this.time = 0;
    this.draw();
  }

  setTime(t: number): void { this.time = t; this.draw(); }

  private span(): number { return Math.max(this.exam?.duration ?? 1, 1); }

  private drawBackground(w: number, h: number, ratio: number): HTMLCanvasElement {
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(w * ratio); canvas.height = Math.round(h * ratio);
    const ctx = canvas.getContext("2d")!;
    ctx.scale(ratio, ratio);
    const s = this.settings!, exam = this.exam;
    const pw = w - PAD.left - PAD.right, ph = h - PAD.top - PAD.bottom;
    const px = (t: number) => PAD.left + (t / this.span()) * pw;
    const py = (f: number) => PAD.top + (1 - Math.min(Math.max(f, 0), s.forceAxisMax) / s.forceAxisMax) * ph;

    ctx.font = "11px system-ui, sans-serif";
    const bands: [string, number, number][] = [["light", s.contactForce, s.lightMax],
      ["medium", s.lightMax, s.mediumMax], ["deep", s.mediumMax, s.forceAxisMax]];
    for (const [name, lo, hi] of bands) {
      ctx.globalAlpha = 0.18; ctx.fillStyle = s.levelColours[name];
      ctx.fillRect(PAD.left, py(hi), pw, py(lo) - py(hi));
      ctx.globalAlpha = 1; ctx.fillStyle = "#555"; ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.fillText(name, PAD.left + 5, (py(lo) + py(hi)) / 2);
    }
    ctx.strokeStyle = "#999"; ctx.lineWidth = 1;
    ctx.strokeRect(PAD.left + 0.5, PAD.top + 0.5, pw, ph);
    ctx.fillStyle = "#555"; ctx.textAlign = "right";
    for (let f = 0; f <= s.forceAxisMax + 1e-9; f += 0.5) ctx.fillText(f.toFixed(1), PAD.left - 5, py(f));
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    const step = [5, 10, 20, 30, 60, 120].find((v) => this.span() / v <= 10) ?? 300;
    for (let t = 0; t <= this.span(); t += step) ctx.fillText(String(t), px(t), PAD.top + ph + 4);
    ctx.fillText(`Time (s)   ·   pressure in ${s.forceUnit}`, PAD.left + pw / 2, h - 15);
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
      ctx.beginPath(); ctx.moveTo(px(phase.start), PAD.top); ctx.lineTo(px(phase.start), PAD.top + ph); ctx.stroke();
      ctx.fillText(phase.label, px(phase.start) + 4, PAD.top + 3);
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
    const x = PAD.left + (this.time / this.span()) * (w - PAD.left - PAD.right);
    ctx.strokeStyle = "#111"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(x, PAD.top); ctx.lineTo(x, h - PAD.bottom); ctx.stroke();
  }
}
