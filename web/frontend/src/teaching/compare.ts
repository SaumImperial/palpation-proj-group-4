// Two examinations side by side with linked playback and a table of differences.

import { View } from "../app";
import { checkbox, clockText, el, fillSelect, guard, lumpsAvailable } from "../dom";
import { state } from "../state";
import { ExamPane, MapMode } from "../widgets/examPane";
import { legend } from "../widgets/mapView";
import { metricTable } from "../widgets/metricTable";
import { Clock, PlaybackBar, spaceToggles } from "../widgets/playback";

export class CompareView implements View {
  title = "Compare two";
  el = el("section");
  private clock = new Clock();
  private bar: PlaybackBar | null = null;
  private barBox = el("div");
  private panes = [new ExamPane(true, false), new ExamPane(true, false)];
  private legendBox = el("div");
  private lumpsBox: HTMLLabelElement;
  private selects = [0, 1].map(() => el("select", { class: "exam-select", onchange: () => guard(() => this.loadPair()) }));
  private align = el("select", { title: "By %: both examinations start and finish together, however long each took",
    onchange: () => guard(() => this.loadPair()) },
    el("option", { value: "seconds" }, "Line up by seconds"), el("option", { value: "percent" }, "Line up by % of examination"));
  private mode = el("select", { onchange: () => this.panes.forEach((p) => p.setMapMode(this.mode.value as MapMode)) },
    el("option", { value: "recent" }, "Map shows: last X seconds"), el("option", { value: "coverage" }, "Map shows: coverage so far"));
  private tableBox = el("div", { class: "scroll compare-table" });
  private pending: [string, string] | null = null;
  private request = 0;

  constructor() {
    const lumps = this.lumpsBox = checkbox("Show lumps", false, (on) => this.panes.forEach((p) => p.setLumpsVisible(on)));
    const columns = this.panes.map((pane, i) =>
      el("div", { class: "compare-col" }, el("label", {}, el("b", {}, `Examination ${"AB"[i]}: `), this.selects[i]), pane.el));
    this.el.append(el("div", { class: "toolbar" }, this.align, this.mode, lumps),
      el("div", { class: "body" }, ...columns, this.tableBox), this.legendBox, this.barBox);
    this.clock.onPosition = (p) => this.tick(p);
    this.panes.forEach((pane) => { pane.onSeek = (t) => this.seekFrom(pane, t); });
    spaceToggles(this.el, this.clock);
  }

  /** Choose both examinations (used by the all-examinations table). */
  openPair(a: string, b: string): void {
    this.pending = [a, b];
    if (!this.el.classList.contains("stale")) { this.applyPending(); guard(() => this.loadPair()); }
  }

  private applyPending(): void {
    if (!this.pending) return;
    this.selects.forEach((s, i) => { s.value = this.pending![i]; });
    this.pending = null;
  }

  async onData(): Promise<void> {
    lumpsAvailable(this.lumpsBox, state.dataset!.hasLumps);
    this.clock.pause();
    const d = state.dataset!;
    this.bar = new PlaybackBar(this.clock, d.settings);
    this.bar.onTrail = () => this.tick(this.clock.position);
    this.barBox.replaceChildren(this.bar.el);
    // a helpful starting pair: the first senior against the first junior
    const senior = d.exams.find((e) => e.level === "senior") ?? d.exams[0];
    const junior = d.exams.find((e) => e.level === "junior") ?? d.exams[d.exams.length - 1];
    this.panes.forEach((p) => p.setScene());
    this.legendBox.replaceChildren(legend(d.settings));
    const options = d.exams.map((e) => ({ value: e.id, label: e.title }));
    this.selects.forEach((s, i) => { fillSelect(s, options, s.value || [senior, junior][i].id); if (!s.value) s.value = [senior, junior][i].id; });
    this.applyPending();
    await this.loadPair();
  }

  private byPercent(): boolean { return this.align.value === "percent"; }

  private async loadPair(): Promise<void> {
    const mine = ++this.request;
    const [a, b] = await Promise.all(this.selects.map((s) => state.exam(s.value)));
    if (mine !== this.request || !this.bar) return;
    this.panes[0].setExam(a);
    this.panes[1].setExam(b);
    const longest = Math.max(a.duration, b.duration, 1);
    if (this.byPercent()) {
      this.bar.formatter = (p) => `${p.toFixed(0)}% of examination`;
      this.clock.setSpan(100, 100 / longest);
    } else {
      this.bar.formatter = (p, span) => `${clockText(p)} / ${clockText(span)}`;
      this.clock.setSpan(longest);
    }
    this.tableBox.replaceChildren(metricTable(state.dataset!.catalogue, { A: a.metrics, B: b.metrics },
      { from: "A", to: "B", title: "B − A" }));
  }

  private tick(position: number): void {
    if (!this.bar) return;
    this.bar.show(position);
    for (const pane of this.panes) {
      const duration = pane.exam?.duration ?? 0;
      pane.setTime(this.byPercent() ? (position / 100) * duration : Math.min(position, duration), this.bar.trailSeconds);
    }
  }

  /** A click on one pressure plot moves both examinations. */
  private seekFrom(pane: ExamPane, t: number): void {
    const duration = pane.exam?.duration ?? 0;
    this.clock.seek(this.byPercent() && duration ? (100 * t) / duration : t);
  }
}
