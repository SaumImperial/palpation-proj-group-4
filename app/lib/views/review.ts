// Single-examination review: maps, pressure plot, playback and a live readout.

import { Exam } from "../api";
import { View } from "../view";
import { checkbox, el, fillSelect, guard, lumpsAvailable } from "../dom";
import { state } from "../state";
import { forceLevel, HANDS } from "../timeline";
import { ExamPane } from "../widgets/examPane";
import { Clock, PlaybackBar, spaceToggles } from "../widgets/playback";

/** Optional add-ons: the teaching extras (jump-to, reference path, notes) plug in here. */
export interface ReviewExtras {
  toolbar: HTMLElement[];
  side: HTMLElement[];
  onData(): void;
  onExam(exam: Exam): void | Promise<void>;
}

export class ReviewView implements View {
  title = "Review";
  el = el("section");
  readonly pane = new ExamPane();
  readonly clock = new Clock();
  private bar: PlaybackBar | null = null;
  private barBox = el("div");
  private select = el("select", { class: "exam-select", onchange: () => guard(() => this.loadExam()) });
  private now = el("div", { class: "now" });
  private extras: ReviewExtras | null;
  private request = 0;
  private padOn = false;
  private lumpsBox: HTMLLabelElement;
  private padBox = checkbox("Pressure pad", false, (on) => { this.padOn = on; guard(() => this.loadPad()); });

  constructor(makeExtras?: (view: ReviewView) => ReviewExtras) {
    this.extras = makeExtras ? makeExtras(this) : null;
    const lumps = this.lumpsBox = checkbox("Show lumps", false, (on) => this.pane.setLumpsVisible(on));
    const missed = checkbox("Highlight missed areas", true, (on) => { this.pane.showMissed = on; this.pane.refresh(); });
    const follow = checkbox("Build coverage up during playback", false, (on) => { this.pane.coverageFollows = on; this.pane.refresh(); });
    this.el.append(
      el("div", { class: "toolbar" }, el("label", {}, "Examination: ", this.select), lumps, missed, follow, this.padBox, ...(this.extras?.toolbar ?? [])),
      el("div", { class: "body" }, this.pane.el,
        el("aside", {}, el("h4", {}, "Right now"), this.now, ...(this.extras?.side ?? []))),
      this.barBox);
    this.clock.onPosition = (t) => this.tick(t);
    this.pane.onSeek = (t) => this.clock.seek(t);
    spaceToggles(this.el, this.clock);
  }

  get examId(): string { return this.select.value; }

  showExam(id: string): void {
    this.select.value = id;
    guard(() => this.loadExam());
  }

  async onData(): Promise<void> {
    this.clock.pause();
    const d = state.dataset!;
    this.bar = new PlaybackBar(this.clock, d.settings);
    this.bar.onTrail = () => this.tick(this.clock.position);
    this.barBox.replaceChildren(this.bar.el);
    this.pane.setScene();
    lumpsAvailable(this.lumpsBox, d.hasLumps);
    fillSelect(this.select, d.exams.map((e) => ({ value: e.id, label: e.title })), this.select.value);
    this.extras?.onData();
    await this.loadExam();
  }

  private async loadExam(): Promise<void> {
    const mine = ++this.request;
    const exam = await state.exam(this.examId);
    if (mine !== this.request) return;            // the user already picked another one
    this.pane.setExam(exam);
    this.clock.setSpan(exam.duration);
    const box = this.padBox.querySelector("input")!;
    box.disabled = !exam.hasPad;
    this.padBox.title = exam.hasPad ? "Show what the pressure pad under the model feels, in place of the finger heat"
      : "This examination has no pressure-pad file.";
    await this.loadPad();
    await this.extras?.onExam(exam);
  }

  /** Fetch the pad frames when the option is on, and hand them to the pane. */
  private async loadPad(): Promise<void> {
    const exam = this.pane.exam, mine = this.request;
    if (!exam) return;
    const frames = this.padOn && exam.hasPad ? await state.padFrames(exam.id) : null;
    if (mine !== this.request || this.pane.exam !== exam) return;
    this.pane.padFrames = frames;
    this.pane.refresh();
  }

  private tick(t: number): void {
    if (!this.bar) return;
    this.bar.show(t);
    this.pane.setTime(t, this.bar.trailSeconds);
    const r = this.pane.readout();
    if (!r) return;
    const s = state.settings;
    const rows = HANDS.map((h) => {
      const level = forceLevel(r.forces[h], s);
      return el("p", {}, el("b", {}, s.handNames[String(h)]), el("br"),
        el("i", { class: "dot big", style: `background:${s.levelColours[level]}` }),
        level === "none" ? " not touching" : ` ${level} pressure`, ` (${r.forces[h].toFixed(2)})`);
    });
    this.now.replaceChildren(...rows,
      el("p", {}, el("b", {}, "Examining"), el("br"), r.phase || "between breasts / not examining"),
      el("p", {}, el("b", {}, "Area palpated so far"), el("br"), el("span", { class: "big-number" }, `${r.coveragePct.toFixed(0)}%`)));
  }
}
