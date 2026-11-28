// Draws the top-down map of the model on a canvas: shaded surface, breast outlines, heat overlay,
// finger paths and finger dots. Screen x = Z (across the chest), screen y = X (head at the top).
// components/common/MapCanvas.tsx owns the canvas and calls draw().

import { Dataset, Surface } from "../api";
import { hillshade } from "../colours";
import { forceLevel } from "../timeline";

export interface Finger { hand: number; x: number; z: number; force: number }
export interface Path { x: ArrayLike<number>; z: ArrayLike<number> }
/** An extra line on the map, such as the ideal route. numbered = label each point 1, 2, 3... */
export interface Overlay { path: Path; colour: string; width?: number; dash?: number[]; numbered?: boolean }
/** Arrow from the finger to the nearest area not yet examined. */
export interface Hint { x0: number; z0: number; x1: number; z1: number }

export class MapPainter {
  private dataset: Dataset | null = null;
  private surface: Surface | null = null;
  private shaded: HTMLCanvasElement | null = null;

  heat: HTMLCanvasElement | null = null;
  /** Where the heat picture sits, in mm. Leave null to cover the coverage grid. */
  heatRect: { x0: number; z0: number; width: number; height: number } | null = null;
  trails: Record<number, Path> = {};
  fingers: Finger[] = [];
  ghost: Path | null = null;
  overlays: Overlay[] = [];
  hint: Hint | null = null;
  showLumps = false;

  /** The last draw's mm-to-pixel mapping, so a mouse position can be turned back into mm. */
  private view = { scale: 1, ox: 0, oy: 0 };

  constructor(private canvas: HTMLCanvasElement) {}

  /** A point on the page (clientX, clientY) as a position on the model in mm. */
  toMm(clientX: number, clientY: number): { x: number; z: number } {
    const r = this.canvas.getBoundingClientRect(), v = this.view;
    return { z: (clientX - r.left - v.ox) / v.scale, x: (clientY - r.top - v.oy) / v.scale };
  }

  setScene(dataset: Dataset | null, surface: Surface | null): void {
    if (dataset === this.dataset && surface === this.surface) return;
    this.dataset = dataset;
    this.surface = surface;
    this.shaded = surface ? hillshade(surface) : null;
  }

  clear(): void {
    this.heat = null; this.heatRect = null; this.trails = {}; this.fingers = []; this.ghost = null; this.hint = null;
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
    this.view = { scale, ox, oy };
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

    ctx.font = "14px system-ui, sans-serif";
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
    for (const o of this.overlays) {
      ctx.strokeStyle = o.colour; ctx.lineWidth = o.width ?? 1.5; ctx.setLineDash(o.dash ?? []);
      line(o.path);
      ctx.setLineDash([]);
      if (o.numbered) {
        ctx.font = "bold 14px system-ui, sans-serif"; ctx.textBaseline = "middle"; ctx.textAlign = "center";
        let n = 0;
        for (let i = 0; i < o.path.x.length; i++) {
          if (Number.isNaN(o.path.x[i])) continue;
          const px = sx(o.path.z[i]), py = sy(o.path.x[i]);
          ctx.fillStyle = o.colour; ctx.beginPath(); ctx.arc(px, py, 11, 0, 2 * Math.PI); ctx.fill();
          ctx.fillStyle = "#fff"; ctx.fillText(String(++n), px, py + 0.5);
        }
        ctx.font = "14px system-ui, sans-serif"; ctx.textBaseline = "alphabetic";
      }
    }
    ctx.lineWidth = 2.5;
    for (const [hand, path] of Object.entries(this.trails)) {
      ctx.strokeStyle = s.handColours[hand];
      line(path);
    }
    if (this.hint) {
      const a = { x: sx(this.hint.z0), y: sy(this.hint.x0) }, b = { x: sx(this.hint.z1), y: sy(this.hint.x1) };
      const angle = Math.atan2(b.y - a.y, b.x - a.x);
      ctx.strokeStyle = ctx.fillStyle = "#7b1fa2"; ctx.lineWidth = 2.5; ctx.setLineDash([6, 4]);
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke(); ctx.setLineDash([]);
      ctx.beginPath(); ctx.moveTo(b.x, b.y);
      ctx.lineTo(b.x - 11 * Math.cos(angle - 0.45), b.y - 11 * Math.sin(angle - 0.45));
      ctx.lineTo(b.x - 11 * Math.cos(angle + 0.45), b.y - 11 * Math.sin(angle + 0.45)); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.arc(b.x, b.y, 9, 0, 2 * Math.PI); ctx.lineWidth = 2; ctx.stroke();
      ctx.font = "bold 14px system-ui, sans-serif"; ctx.textAlign = "left"; ctx.fillText("next", b.x + 12, b.y - 8);
      ctx.font = "14px system-ui, sans-serif";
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
