// Top-down map of the model: shaded surface, breast outlines, heat overlay, finger paths.
// Screen x = Z (across the chest), screen y = X (head at the top).

import { Dataset, Surface } from "../api";
import { hillshade } from "../colours";
import { el } from "../dom";
import { forceLevel } from "../timeline";

export interface Finger { hand: number; x: number; z: number; force: number }
export interface Path { x: ArrayLike<number>; z: ArrayLike<number> }

export class MapView {
  readonly el: HTMLDivElement;
  private title = el("div", { class: "map-title" });
  private canvas = el("canvas");
  private dataset: Dataset | null = null;
  private surface: Surface | null = null;
  private shaded: HTMLCanvasElement | null = null;

  heat: HTMLCanvasElement | null = null;
  /** Where the heat picture sits, in mm. Leave null to cover the coverage grid. */
  heatRect: { x0: number; z0: number; width: number; height: number } | null = null;
  trails: Record<number, Path> = {};
  fingers: Finger[] = [];
  ghost: Path | null = null;
  showLumps = false;

  constructor(title = "") {
    this.title.textContent = title;
    this.el = el("div", { class: "map" }, this.title, this.canvas);
    new ResizeObserver(() => this.draw()).observe(this.el);
  }

  setTitle(text: string): void { this.title.textContent = text; }

  setScene(dataset: Dataset, surface: Surface | null): void {
    this.dataset = dataset;
    this.surface = surface;
    this.shaded = surface ? hillshade(surface) : null;
    this.clear();
  }

  clear(): void {
    this.heat = null; this.heatRect = null; this.trails = {}; this.fingers = []; this.ghost = null;
    this.draw();
  }

  draw(): void {
    const d = this.dataset;
    const ratio = window.devicePixelRatio || 1;
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h) return;
    if (this.canvas.width !== Math.round(w * ratio) || this.canvas.height !== Math.round(h * ratio)) {
      this.canvas.width = Math.round(w * ratio);
      this.canvas.height = Math.round(h * ratio);
    }
    const ctx = this.canvas.getContext("2d")!;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, w, h);
    if (!d) return;

    // fit the coverage grid (plus a margin) into the canvas, keeping mm square
    const g = d.grid;
    const left = g.z0 - 15, top = g.x0 - 22, width = g.nz * g.cell + 30, height = g.nx * g.cell + 34;
    const scale = Math.min(w / width, h / height);
    const ox = (w - width * scale) / 2 - left * scale, oy = (h - height * scale) / 2 - top * scale;
    const sx = (z: number) => z * scale + ox, sy = (x: number) => x * scale + oy;
    const s = d.settings;

    if (this.shaded && this.surface) {
      const f = this.surface;
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(this.shaded, sx(f.z0 - f.dz / 2), sy(f.x0 - f.dx / 2), f.nz * f.dz * scale, f.nx * f.dx * scale);
    }
    if (this.heat) {
      ctx.imageSmoothingEnabled = false;
      const r = this.heatRect ?? { x0: g.x0, z0: g.z0, width: g.nz * g.cell, height: g.nx * g.cell };
      ctx.drawImage(this.heat, sx(r.z0), sy(r.x0), r.width * scale, r.height * scale);
    }

    ctx.font = "12px system-ui, sans-serif";
    ctx.textAlign = "center";
    for (const b of d.breasts) {
      ctx.strokeStyle = "#444"; ctx.lineWidth = 1.5; ctx.setLineDash([]);
      ctx.beginPath(); ctx.arc(sx(b.cz), sy(b.cx), b.radius * scale, 0, 2 * Math.PI); ctx.stroke();
      ctx.lineWidth = 1; ctx.setLineDash([2, 3]);
      ctx.beginPath();
      ctx.moveTo(sx(b.cz - b.radius), sy(b.cx)); ctx.lineTo(sx(b.cz + b.radius), sy(b.cx));
      ctx.moveTo(sx(b.cz), sy(b.cx - b.radius)); ctx.lineTo(sx(b.cz), sy(b.cx + b.radius));
      ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = "#333";
      ctx.fillText(b.label, sx(b.cz), sy(b.cx - b.radius) - 5);
    }
    if (this.showLumps) {
      ctx.strokeStyle = ctx.fillStyle = s.lumpColour; ctx.lineWidth = 2; ctx.textBaseline = "middle";
      for (const l of d.lumps) {
        ctx.beginPath(); ctx.arc(sx(l.z), sy(l.x), l.radius * scale, 0, 2 * Math.PI); ctx.stroke();
        ctx.fillText(String(l.id), sx(l.z), sy(l.x));
      }
      ctx.textBaseline = "alphabetic";
    }

    const line = (p: Path) => {
      ctx.beginPath();
      let pen = false;
      for (let i = 0; i < p.x.length; i++) {
        if (Number.isNaN(p.x[i])) { pen = false; continue; }      // NaN breaks the line
        if (pen) ctx.lineTo(sx(p.z[i]), sy(p.x[i])); else ctx.moveTo(sx(p.z[i]), sy(p.x[i]));
        pen = true;
      }
      ctx.stroke();
    };
    ctx.lineJoin = "round";
    if (this.ghost) {
      ctx.strokeStyle = s.ghostColour; ctx.lineWidth = 1.5; ctx.setLineDash([5, 4]);
      line(this.ghost);
      ctx.setLineDash([]);
    }
    ctx.lineWidth = 2.5;
    for (const [hand, path] of Object.entries(this.trails)) {
      ctx.strokeStyle = s.handColours[hand];
      line(path);
    }
    // finger dots: fill shows the pressure level, ring shows which hand, size grows with force
    for (const f of this.fingers) {
      const radius = (11 + 16 * Math.min(Math.max(f.force, 0), 1.2)) / 2;
      ctx.beginPath(); ctx.arc(sx(f.z), sy(f.x), radius, 0, 2 * Math.PI);
      ctx.fillStyle = s.levelColours[forceLevel(f.force, s)]; ctx.fill();
      ctx.strokeStyle = s.handColours[String(f.hand)]; ctx.lineWidth = 2.5; ctx.stroke();
    }
  }
}

export function legend(s: Dataset["settings"]): HTMLDivElement {
  const dot = (colour: string, text: string, square = false) =>
    el("span", { class: "legend-item" }, el("i", { class: square ? "square" : "dot", style: `background:${colour}` }), text);
  return el("div", { class: "legend" },
    dot(s.handColours["1"], "left finger path"), dot(s.handColours["2"], "right finger path"),
    el("span", { class: "sep" }, "pressure:"),
    dot(s.levelColours.light, "light"), dot(s.levelColours.medium, "medium"), dot(s.levelColours.deep, "deep"),
    el("span", { class: "sep" }, ""), dot("#238b45", "examined", true), dot(s.missedColour, "missed", true));
}
