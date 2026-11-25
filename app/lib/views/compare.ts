// Several examinations side by side (two to start with, up to four) with linked playback and a table of measures.

import { Exam } from "../api";
import { View } from "../view";
import { checkbox, clockText, el, fillSelect, guard, lumpsAvailable } from "../dom";
import { state } from "../state";
import { ExamPane, MapMode } from "../widgets/examPane";
import { legend } from "../widgets/mapView";
import { metricTable } from "../widgets/metricTable";
import { Clock, PlaybackBar, spaceToggles } from "../widgets/playback";

const START = 2, MOST = 4;
const LETTERS = "ABCD";

interface Slot { pane: ExamPane; select: HTMLSelectElement; remove: HTMLButtonElement; el: HTMLElement }

export class CompareView implements View {
  title = "Compare";
  el = el("section");
  private clock = new Clock();
  private bar: PlaybackBar | null = null;
  private barBox = el("div");
  private slots: Slot[] = [];
  private cols = el("div", { class: "compare-cols" });
  private legendBox = el("div");
  private lumpsBox: HTMLLabelElement;
  private tableOn: HTMLLabelElement;
  private add = el("button", { onclick: () => guard(() => this.addSlot()) }, "+ Add recording");
  private align = el("select", { title: "By %: every examination starts and finishes together, however long each took",
    onchange: () => guard(() => this.load()) },
    el("option", { value: "seconds" }, "Line up by seconds"), el("option", { value: "percent" }, "Line up by % of examination"));
  private mode = el("select", { onchange: () => this.slots.forEach((s) => s.pane.setMapMode(this.mode.value as MapMode)) },
    el("option", { value: "recent" }, "Map shows: last X seconds"), el("option", { value: "coverage" }, "Map shows: coverage so far"));
  private tableBox = el("div", { class: "scroll compare-table card" });
  private pending: string[] | null = null;
  private request = 0;
  private lumps = false;

  constructor() {
    this.lumpsBox = checkbox("Show lumps", false, (on) => { this.lumps = on; this.slots.forEach((s) => s.pane.setLumpsVisible(on)); });
    this.tableOn = checkbox("Measures table", true, (on) => { this.tableBox.hidden = !on; this.redraw(); });
    this.el.append(el("div", { class: "toolbar" }, this.add, this.align, this.mode, this.lumpsBox, this.tableOn),
      el("div", { class: "body" }, this.cols, this.tableBox), this.legendBox, this.barBox);
    this.clock.onPosition = (p) => this.tick(p);
    spaceToggles(this.el, this.clock);
  }

  /** Choose the examinations (used by the all-examinations table). */
  openSet(ids: string[]): void {
    this.pending = ids.slice(0, MOST);
    if (!this.el.classList.contains("stale") && state.dataset) guard(() => this.applyPending());
  }

  openPair(a: string, b: string): void { this.openSet([a, b]); }

  private async applyPending(): Promise<void> {
    if (!this.pending) return;
    const ids = this.pending;
    this.pending = null;
    while (this.slots.length < ids.length) this.makeSlot(ids[this.slots.length]);
    while (this.slots.length > Math.max(ids.length, START)) this.dropSlot(this.slots[this.slots.length - 1], false);
    ids.forEach((id, i) => { this.slots[i].select.value = id; });
    await this.load();
  }

  private options() { return state.dataset!.exams.map((e) => ({ value: e.id, label: e.title })); }

  private makeSlot(initial?: string): Slot {
    const pane = new ExamPane(true, false);
    pane.setScene();
    pane.setMapMode(this.mode.value as MapMode);
    pane.setLumpsVisible(this.lumps);
    const select = el("select", { class: "exam-select", onchange: () => guard(() => this.load()) });
    const remove = el("button", { class: "icon", title: "Remove this recording", onclick: () => guard(() => this.dropSlot(slot)) }, "×");
    fillSelect(select, this.options(), initial);
    const tag = el("b", { class: "tag" });
    const slot: Slot = { pane, select, remove, el: el("div", { class: "compare-col card" }, el("div", { class: "col-head" }, tag, select, remove), pane.el) };
    pane.onSeek = (t) => this.seekFrom(pane, t);
    this.slots.push(slot);
    this.cols.append(slot.el);
    this.relabel();
    return slot;
  }

  private async addSlot(): Promise<void> {
    if (this.slots.length >= MOST) return;
    const used = new Set(this.slots.map((s) => s.select.value));
    const next = state.dataset!.exams.find((e) => !used.has(e.id))?.id;
    this.makeSlot(next);
    await this.load();
  }

  private async dropSlot(slot: Slot, reload = true): Promise<void> {
    if (this.slots.length <= START) return;
    slot.el.remove();
    this.slots = this.slots.filter((s) => s !== slot);
    this.relabel();
    if (reload) await this.load();
  }

  private relabel(): void {
    this.slots.forEach((s, i) => {
      (s.el.querySelector(".tag") as HTMLElement).textContent = LETTERS[i];
      s.remove.disabled = this.slots.length <= START;
    });
    this.cols.dataset.count = String(this.slots.length);
    this.add.disabled = this.slots.length >= MOST;
    this.redraw();
  }

  private redraw(): void { requestAnimationFrame(() => this.slots.forEach((s) => s.pane.refresh())); }

  async onData(): Promise<void> {
    lumpsAvailable(this.lumpsBox, state.dataset!.hasLumps);
    this.clock.pause();
    const d = state.dataset!;
    this.bar = new PlaybackBar(this.clock, d.settings);
    this.bar.onTrail = () => this.tick(this.clock.position);
    this.barBox.replaceChildren(this.bar.el);
    this.legendBox.replaceChildren(legend(d.settings));
    const keep = this.slots.map((s) => s.select.value);
    this.slots.forEach((s) => s.el.remove());
    this.slots = [];
    const ids = d.exams.map((e) => e.id);
    const start = keep.filter((id) => ids.includes(id));
    while (start.length < START) start.push(ids.find((id) => !start.includes(id)) ?? ids[0]);
    start.forEach((id) => this.makeSlot(id));
    if (this.pending) await this.applyPending(); else await this.load();
  }

  private byPercent(): boolean { return this.align.value === "percent"; }

  private async load(): Promise<void> {
    const mine = ++this.request;
    const exams: Exam[] = await Promise.all(this.slots.map((s) => state.exam(s.select.value)));
    if (mine !== this.request || !this.bar) return;
    exams.forEach((e, i) => this.slots[i].pane.setExam(e));
    const longest = Math.max(...exams.map((e) => e.duration), 1);
    if (this.byPercent()) {
      this.bar.formatter = (p) => `${p.toFixed(0)}% of examination`;
      this.clock.setSpan(100, 100 / longest);
    } else {
      this.bar.formatter = (p, span) => `${clockText(p)} / ${clockText(span)}`;
      this.clock.setSpan(longest);
    }
    const columns = Object.fromEntries(exams.map((e, i) => [`${LETTERS[i]}: ${e.id}`, e.metrics]));
    const names = Object.keys(columns);
    this.tableBox.replaceChildren(metricTable(state.dataset!.catalogue, columns,
      exams.length === 2 ? { from: names[0], to: names[1], title: "B − A" } : undefined));
    this.tick(this.clock.position);
  }

  private tick(position: number): void {
    if (!this.bar) return;
    this.bar.show(position);
    for (const { pane } of this.slots) {
      const duration = pane.exam?.duration ?? 0;
      pane.setTime(this.byPercent() ? (position / 100) * duration : Math.min(position, duration), this.bar.trailSeconds);
    }
  }

  /** A click on any pressure plot moves every examination. */
  private seekFrom(pane: ExamPane, t: number): void {
    const duration = pane.exam?.duration ?? 0;
    this.clock.seek(this.byPercent() && duration ? (100 * t) / duration : t);
  }
}
