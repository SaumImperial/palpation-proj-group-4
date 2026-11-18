// 3D view of the model surface with the finger path and current finger positions.

import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { Line2 } from "three/examples/jsm/lines/Line2.js";
import { LineGeometry } from "three/examples/jsm/lines/LineGeometry.js";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { Exam, Surface } from "../api";
import { View } from "../app";
import { el, fillSelect, guard } from "../dom";
import { state } from "../state";
import { countUpTo, forceLevel, HANDS, valueAt } from "../timeline";
import { Clock, PlaybackBar, spaceToggles } from "../widgets/playback";

const LIFT_MM = 3;      // draw paths just above the skin so they are not hidden by it
const STEP = 2;         // use every 2nd height-map cell: plenty for display

/** Tracker frame (X head-to-feet, Y height, Z across) -> screen frame (right, up, towards the viewer). */
const toScene = (x: number, y: number, z: number) => new THREE.Vector3(z, y, x);

export class View3D implements View {
  title = "3D view";
  el = el("section");
  private clock = new Clock();
  private bar: PlaybackBar | null = null;
  private barBox = el("div");
  private select = el("select", { class: "exam-select", onchange: () => guard(() => this.loadExam()) });
  private holder = el("div", { class: "stage" });
  private exam: Exam | null = null;
  private pos: Record<number, THREE.Vector3[]> = {};
  private renderer: THREE.WebGLRenderer | null = null;
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(40, 1, 10, 5000);
  private controls: OrbitControls | null = null;
  private skin: THREE.Mesh | null = null;
  private perExam = new THREE.Group();
  private trails: Record<number, Line2> = {};
  private dots: Record<number, THREE.Mesh> = {};
  private failed = false;

  constructor() {
    this.el.append(
      el("div", { class: "toolbar" }, el("label", {}, "Examination: ", this.select),
        el("span", { class: "hint" }, "Drag to rotate, scroll to zoom. Thin line = whole path while touching; thick line = last X seconds.")),
      this.holder, this.barBox);
    this.clock.onPosition = (t) => this.tick(t);
    spaceToggles(this.el, this.clock);
    new ResizeObserver(() => this.resize()).observe(this.holder);
  }

  private setUp(): void {
    if (this.renderer || this.failed) return;
    try {
      this.renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch {
      // no usable graphics: the rest of the app still works
      this.failed = true;
      this.holder.replaceChildren(el("p", { class: "hint centre" },
        "The 3D view is not available in this browser (no WebGL graphics). All other tabs work normally."));
      return;
    }
    this.renderer.setPixelRatio(window.devicePixelRatio || 1);
    this.holder.replaceChildren(this.renderer.domElement);
    this.scene.background = new THREE.Color("#f4f4f4");
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8d7b70, 1.6));
    const sun = new THREE.DirectionalLight(0xffffff, 1.4);
    sun.position.set(-150, 400, -300);
    this.scene.add(sun, this.perExam);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.addEventListener("change", () => this.render());
    this.controls.maxPolarAngle = Math.PI * 0.49;          // do not go under the table
  }

  private buildSkin(s: Surface): void {
    if (this.skin) { this.scene.remove(this.skin); this.skin.geometry.dispose(); }
    const nx = Math.floor((s.nx - 1) / STEP) + 1, nz = Math.floor((s.nz - 1) / STEP) + 1;
    const points = new Float32Array(nx * nz * 3);
    for (let i = 0; i < nx; i++) {
      for (let j = 0; j < nz; j++) {
        const x = s.x0 + i * STEP * s.dx, z = s.z0 + j * STEP * s.dz;
        points.set([z, s.height[i * STEP * s.nz + j * STEP], x], (i * nz + j) * 3);
      }
    }
    const index: number[] = [];
    for (let i = 0; i < nx - 1; i++) {
      for (let j = 0; j < nz - 1; j++) {
        const a = i * nz + j, b = a + 1, c = a + nz, d = c + 1;
        index.push(a, c, b, b, c, d);
      }
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(points, 3));
    geometry.setIndex(index);
    geometry.computeVertexNormals();
    this.skin = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: "#e6c3ab", roughness: 0.85, side: THREE.DoubleSide }));
    this.scene.add(this.skin);
  }

  /** Finger height for drawing. A pressing finger sinks below the undeformed skin and would be
   *  hidden, so it is never drawn lower than the surface. */
  private onSkin(x: number, y: number, z: number): number {
    const s = state.surface;
    if (!s) return y + LIFT_MM;
    const i = Math.min(Math.max(Math.ceil((x - s.x0) / s.dx), 1), s.nx - 1);
    const j = Math.min(Math.max(Math.ceil((z - s.z0) / s.dz), 1), s.nz - 1);
    const h = (a: number, b: number) => s.height[a * s.nz + b];
    return Math.max(y, h(i - 1, j - 1), h(i - 1, j), h(i, j - 1), h(i, j)) + LIFT_MM;
  }

  async onData(): Promise<void> {
    this.clock.pause();
    const d = state.dataset!;
    this.setUp();
    this.bar = new PlaybackBar(this.clock, d.settings);
    this.bar.onTrail = () => this.tick(this.clock.position);
    this.barBox.replaceChildren(this.bar.el);
    fillSelect(this.select, d.exams.map((e) => ({ value: e.id, label: e.title })), this.select.value);
    if (this.renderer) {
      if (state.surface) this.buildSkin(state.surface);
      const cz = d.breasts.reduce((a, b) => a + b.cz, 0) / d.breasts.length;
      const cx = d.breasts.reduce((a, b) => a + b.cx, 0) / d.breasts.length;
      this.controls!.target.set(cz, 90, cx);
      this.camera.position.set(cz, 560, cx + 330);          // above, from the feet end
      this.controls!.update();
    }
    await this.loadExam();
  }

  private async loadExam(): Promise<void> {
    const id = this.select.value;
    const exam = await state.exam(id);
    if (id !== this.select.value) return;
    this.exam = exam;
    const c = exam.samples, s = state.settings;
    for (const h of HANDS) {
      this.pos[h] = c.t.map((_, i) => toScene(c[`x${h}`][i], this.onSkin(c[`x${h}`][i], c[`y${h}`][i], c[`z${h}`][i]), c[`z${h}`][i]));
    }
    if (this.renderer) {
      this.perExam.clear();
      for (const h of HANDS) {
        // thin line: segments between consecutive samples where this finger is touching
        const f = c[`f${h}`], pts: THREE.Vector3[] = [];
        for (let i = 0; i + 1 < f.length; i++) {
          if (f[i] > s.contactForce && f[i + 1] > s.contactForce) pts.push(this.pos[h][i], this.pos[h][i + 1]);
        }
        const colour = s.handColours[String(h)];
        this.perExam.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts),
          new THREE.LineBasicMaterial({ color: colour, transparent: true, opacity: 0.7 })));
        this.trails[h] = new Line2(new LineGeometry(), new LineMaterial({ color: colour, linewidth: 4 }));
        this.dots[h] = new THREE.Mesh(new THREE.SphereGeometry(1, 20, 14), new THREE.MeshBasicMaterial());
        this.perExam.add(this.trails[h], this.dots[h]);
      }
    }
    this.clock.setSpan(exam.duration);
  }

  private tick(t: number): void {
    this.bar?.show(t);
    const exam = this.exam;
    if (!exam || !this.renderer || !this.bar) return;
    const c = exam.samples, s = state.settings;
    const i1 = countUpTo(c.t, t), i0 = countUpTo(c.t, t - this.bar.trailSeconds - 1e-9);
    for (const h of HANDS) {
      const x = valueAt(c.t, c[`x${h}`], t), y = valueAt(c.t, c[`y${h}`], t), z = valueAt(c.t, c[`z${h}`], t);
      const now = toScene(x, this.onSkin(x, y, z), z);
      const path = [...this.pos[h].slice(i0, i1), now];
      if (path.length < 2) path.push(now);
      const flat: number[] = [];
      for (const p of path) flat.push(p.x, p.y, p.z);
      // a fat-line geometry cannot change length, so make a fresh one each time
      this.trails[h].geometry.dispose();
      this.trails[h].geometry = new LineGeometry().setPositions(flat);
      const force = valueAt(c.t, c[`f${h}`], t);
      this.dots[h].position.copy(now);
      this.dots[h].scale.setScalar(4 + 5 * Math.min(Math.max(force, 0), 1.2));
      (this.dots[h].material as THREE.MeshBasicMaterial).color.set(s.levelColours[forceLevel(force, s)]);
    }
    this.render();
  }

  private resize(): void {
    const w = this.holder.clientWidth, h = this.holder.clientHeight;
    if (!this.renderer || !w || !h) return;
    this.renderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    for (const line of Object.values(this.trails)) (line.material as LineMaterial).resolution.set(w, h);
    this.render();
  }

  private render(): void { this.renderer?.render(this.scene, this.camera); }

  onShow(): void { this.resize(); }
}
