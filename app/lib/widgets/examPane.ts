// One examination on screen: map(s) plus pressure plot, driven by a time value.
// Used once in the review view and twice in the comparison view.

import { Exam } from "../api";
import { cellCanvas, paintCoverage, paintPad, paintRecent, rgb } from "../colours";
import { el } from "../dom";
import { state } from "../state";
import { countUpTo, coverageSoFar, dwellBetween, fingerOffsets, HANDS, valueAt } from "../timeline";
import { Finger, legend, MapView, Path } from "./mapView";
import { PressurePlot } from "./pressurePlot";

export type MapMode = "recent" | "coverage";
interface MapSlot { view: MapView; mode: MapMode; layer: ReturnType<typeof cellCanvas> | null; drawn: string }

export class ExamPane {
  readonly el: HTMLDivElement;
  readonly plot = new PressurePlot();
  exam: Exam | null = null;
  showMissed = true;
  coverageFollows: boolean;        // false = coverage map shows the whole examination
  time = 0;
  private trail = 10;
  private maps: MapSlot[];
  private legendBox = el("div");
  private offsets: [number, number][] = [];
  private recent = new Float32Array(0);
  /** Pressure-pad frames for this examination; when set, the live map shows the pad instead of finger heat. */
  padFrames: Uint8Array | null = null;
  private padLayer: ReturnType<typeof cellCanvas> | null = null;
  /** Called when the user clicks on the pressure plot. */
  onSeek: (t: number) => void = () => {};

  constructor(singleMap = false, private withLegend = true) {
    this.coverageFollows = singleMap;
    const modes: MapMode[] = singleMap ? ["recent"] : ["recent", "coverage"];
    this.maps = modes.map((mode) => ({ view: new MapView(), mode, layer: null, drawn: "" }));
    this.plot.onSeek = (t) => this.onSeek(t);
    this.el = el("div", { class: "pane" },
      el("div", { class: "maps" }, ...this.maps.map((m) => m.view.el)), this.plot.el, this.legendBox);
    this.retitle();
  }

  /** Call after a new dataset is loaded. */
  setScene(): void {
    const d = state.dataset!;
    this.offsets = fingerOffsets(d.grid, d.settings);
    this.recent = new Float32Array(d.grid.nx * d.grid.nz);
    for (const m of this.maps) { m.view.setScene(d, state.surface); m.layer = cellCanvas(d.grid); }
    this.padLayer = cellCanvas({ nx: d.pad.rows, nz: d.pad.cols });
    if (this.withLegend) this.legendBox.replaceChildren(legend(d.settings));
    this.setExam(null);
  }

  setExam(exam: Exam | null): void {
    this.exam = exam;
    this.padFrames = null;
    this.plot.setExam(exam, state.settings);
    for (const m of this.maps) { m.drawn = ""; if (!exam) m.view.clear(); }
    if (exam) this.setTime(0, this.trail);
  }

  /** For a single-map pane: switch between last X seconds and coverage. */
  setMapMode(mode: MapMode): void {
    for (const m of this.maps) m.mode = mode;
    this.retitle();
    this.refresh();
  }

  setLumpsVisible(on: boolean): void {
    for (const m of this.maps) { m.view.showLumps = on; m.view.draw(); }
  }

  /** Faint reference path (for example a senior's) behind the maps. Only the touching parts are drawn. */
  setGhost(exam: Exam | null): void {
    let path: Path | null = null;
    if (exam) {
      const c = exam.samples, limit = state.settings.contactForce;
      const lead = (i: number) => (c.f2[i] > c.f1[i] ? 2 : 1);
      const on = (i: number) => Math.max(c.f1[i], c.f2[i]) > limit;
      path = { x: c.t.map((_, i) => (on(i) ? c[`x${lead(i)}`][i] : NaN)), z: c.t.map((_, i) => (on(i) ? c[`z${lead(i)}`][i] : NaN)) };
    }
    for (const m of this.maps) { m.view.ghost = path; m.view.draw(); }
  }

  refresh(): void {
    for (const m of this.maps) m.drawn = "";
    this.retitle();
    this.setTime(this.time, this.trail);
  }

  private retitle(): void {
    for (const m of this.maps) {
      m.view.setTitle(m.mode === "recent" && this.padFrames ? "Pressure pad under the model, right now"
        : m.mode === "recent" ? `Last ${this.trail} seconds`
        : this.coverageFollows ? "Coverage so far" : "Coverage: whole examination");
    }
  }

  setTime(t: number, trail: number): void {
    if (trail !== this.trail) { this.trail = trail; this.retitle(); }
    this.time = t;
    const exam = this.exam;
    if (!exam) return;
    this.plot.setTime(t);
    const d = state.dataset!, c = exam.samples, grid = d.grid;
    const i1 = countUpTo(c.t, t), i0 = countUpTo(c.t, t - trail - 1e-9);
    const fingers: Finger[] = [];
    const trails: Record<number, Path> = {};
    for (const h of HANDS) {
      const x = valueAt(c.t, c[`x${h}`], t), z = valueAt(c.t, c[`z${h}`], t);
      fingers.push({ hand: h, x, z, force: valueAt(c.t, c[`f${h}`], t) });
      trails[h] = { x: [...c[`x${h}`].slice(i0, i1), x], z: [...c[`z${h}`].slice(i0, i1), z] };
    }
    for (const m of this.maps) {
      m.view.fingers = fingers;
      m.view.trails = m.mode === "recent" ? trails : {};
      // the heat picture only changes when a new 10-per-second sample enters or leaves
      const pad = m.mode === "recent" ? this.padFrames : null;
      const key = pad ? `p${i1}` : m.mode === "recent" ? `r${i0}:${i1}` : `c${this.coverageFollows ? i1 : -1}:${this.showMissed}`;
      if (m.drawn !== key && pad && this.padLayer) {
        m.drawn = key;
        const size = d.pad.rows * d.pad.cols, i = Math.max(i1 - 1, 0);
        paintPad(this.padLayer.image, pad.subarray(i * size, (i + 1) * size),
          rgb(d.settings.padColours[0]), rgb(d.settings.padColours[1]), d.settings.padDisplayMax);
        this.padLayer.ctx.putImageData(this.padLayer.image, 0, 0);
        m.view.heat = this.padLayer.canvas;
        m.view.heatRect = { x0: d.pad.x0, z0: d.pad.z0, width: d.pad.cols * d.pad.pitch, height: d.pad.rows * d.pad.pitch };
      } else if (m.drawn !== key && m.layer) {
        m.drawn = key;
        m.view.heatRect = null;
        if (m.mode === "recent") {
          dwellBetween(exam, i0, i1, grid, d.settings, this.offsets, this.recent);
          paintRecent(m.layer.image, this.recent);
        } else {
          const first = exam.firstTouch;
          const examined = this.coverageFollows ? (i: number) => first[i] >= 0 && first[i] <= t : (i: number) => exam.dwell[i] > 0;
          paintCoverage(m.layer.image, exam.dwell, examined, grid, this.showMissed ? rgb(d.settings.missedColour) : null);
        }
        m.layer.ctx.putImageData(m.layer.image, 0, 0);
        m.view.heat = m.layer.canvas;
      }
      m.view.draw();
    }
  }

  /** Numbers for "right now", for labels beside the pane. */
  readout(): { forces: Record<number, number>; phase: string; coveragePct: number } | null {
    const exam = this.exam;
    if (!exam) return null;
    const forces: Record<number, number> = {};
    for (const h of HANDS) forces[h] = valueAt(exam.samples.t, exam.samples[`f${h}`], this.time);
    const phase = exam.phases.find((p) => p.start <= this.time && this.time <= p.end)?.label ?? "";
    return { forces, phase, coveragePct: coverageSoFar(exam, state.dataset!.grid, this.time) };
  }
}
