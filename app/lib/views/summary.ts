// Report for one examination: checklist score, every measure against the group, maps, coverage over time,
// feedback, what the examiner said, and the PDF reports.

import { api, Exam, MetricInfo, TableData } from "../api";
import { View } from "../view";
import { cellCanvas, paintCoverage, rgb } from "../colours";
import { clockText, el, fillSelect, formatValue, guard } from "../dom";
import { state } from "../state";
import { Chart, paintLine } from "../widgets/charts";
import { MapView } from "../widgets/mapView";

const EVENT_COLOURS: Record<string, string> = { lump_reported: "#7b1fa2", side_switch: "#2f6fb5", exam_start: "#2e7d32", exam_end: "#2e7d32" };

interface Rank { rank: number; n: number; median: number; min: number; max: number }

function rankOf(table: TableData, id: string, key: string): Rank | null {
  const values = table.rows.map((r) => r[key]).filter((v): v is number => typeof v === "number");
  const mine = table.rows.find((r) => r.exam_id === id)?.[key];
  if (typeof mine !== "number" || !values.length) return null;
  const sorted = [...values].sort((a, b) => a - b), mid = sorted.length / 2;
  const median = sorted.length % 2 ? sorted[Math.floor(mid)] : (sorted[mid - 1] + sorted[mid]) / 2;
  return { rank: values.filter((v) => v > mine).length + 1, n: values.length, median, min: sorted[0], max: sorted[sorted.length - 1] };
}

/** A small bar showing where this value sits between the lowest and highest examination. */
function strip(value: number | null | undefined, r: Rank | null): HTMLElement {
  if (value == null || !r || r.max <= r.min) return el("span", { class: "strip empty" });
  const at = (v: number) => `${(100 * (v - r.min)) / (r.max - r.min)}%`;
  return el("span", { class: "strip", title: "lowest to highest of all examinations" },
    el("i", { class: "median", style: `left:${at(r.median)}` }), el("i", { class: "me", style: `left:${at(value)}` }));
}

export class SummaryView implements View {
  title = "Report";
  el = el("section");
  private select = el("select", { class: "exam-select", onchange: () => guard(() => this.refresh()) });
  private score = el("div", { class: "card score" });
  private measures = el("div", { class: "card measures" });
  private map = new MapView();
  private mapMode: "coverage" | "depth" = "coverage";
  private mapButtons = el("div", { class: "seg" });
  private mapKey = el("div", { class: "legend" });
  private curve = new Chart("chart curve");
  private tips = el("ul", { class: "tips" });
  private said = el("div", { class: "card said" });
  private report = el("a", { class: "button primary", target: "_blank" }, "Download PDF report");
  private all = el("a", { class: "button", title: "Every examination's report in one zip file" }, "Download all reports");
  private exam: Exam | null = null;

  constructor() {
    this.map.showLumps = true;
    for (const [mode, label] of [["coverage", "Coverage"], ["depth", "Pressure depth"]] as const) {
      this.mapButtons.append(el("button", { class: mode === this.mapMode ? "on" : "", onclick: () => this.setMapMode(mode) }, label));
    }
    this.el.append(
      el("div", { class: "toolbar" }, el("label", {}, "Examination ", this.select), el("span", { class: "grow" }), this.all, this.report),
      el("div", { class: "report-grid" },
        el("div", { class: "report-col" }, this.score, this.measures),
        el("div", { class: "report-col" },
          el("div", { class: "card map-card" }, el("div", { class: "card-head" }, el("h3", {}, "Where they examined"), this.mapButtons),
            this.map.el, this.mapKey),
          el("div", { class: "card" }, el("h3", {}, "How quickly the area was covered"), this.curve.el),
          el("div", { class: "card" }, el("h3", {}, "Feedback"), this.tips),
          this.said)));
  }

  showExam(id: string): void {
    this.select.value = id;
    guard(() => this.refresh());
  }

  async onData(): Promise<void> {
    const d = state.dataset!;
    this.map.setScene(d, state.surface);
    fillSelect(this.select, d.exams.map((e) => ({ value: e.id, label: e.title })), this.select.value);
    this.all.href = api.allReportsUrl(state.trim);
    await this.refresh();
  }

  private async refresh(): Promise<void> {
    const id = this.select.value;
    const [exam, table] = await Promise.all([state.exam(id), state.table()]);
    if (id !== this.select.value) return;
    this.exam = exam;
    this.showScore(exam, table);
    this.showMeasures(exam, table);
    this.paintMap();
    this.showCurve(exam);
    this.tips.replaceChildren(...exam.tips.map((t) => el("li", {}, t)));
    this.showSaid(exam);
    this.report.href = api.reportUrl(id, state.trim);
  }

  private showScore(exam: Exam, table: TableData): void {
    const passed = exam.checklist.filter((c) => c.passed).length;
    const coverage = rankOf(table, exam.id, "coverage_total_pct");
    this.score.replaceChildren(...[
      el("div", { class: "score-big" }, el("b", {}, `${passed}`), el("span", {}, ` / ${exam.checklist.length}`),
        el("small", {}, "checklist points met")),
      el("ul", { class: "checks" }, ...exam.checklist.map((c) => el("li", { class: c.passed ? "pass" : "fail" },
        el("i", {}, c.passed ? "✓" : "✗"), el("div", {}, el("b", {}, c.label), el("small", {}, c.detail))))),
      coverage ? el("p", { class: "hint" }, `Coverage ranks ${coverage.rank} of ${coverage.n} examinations in this study.`) : null,
    ].filter((n): n is NonNullable<typeof n> => n !== null));
  }

  private showMeasures(exam: Exam, table: TableData): void {
    const catalogue = state.dataset!.catalogue;
    const body = el("tbody");
    for (const group of [...new Set(catalogue.map((i) => i.group))]) {
      body.append(el("tr", { class: "group" }, el("td", { colSpan: 5 }, group)));
      for (const info of catalogue.filter((i: MetricInfo) => i.group === group)) {
        const value = exam.metrics[info.key], r = rankOf(table, exam.id, info.key);
        body.append(el("tr", {}, el("td", {}, info.label),
          el("td", { class: "num strong" }, formatValue(value, info)),
          el("td", { class: "num" }, r ? formatValue(r.median, info) : "–"),
          el("td", { class: "num" }, r ? `${r.rank} of ${r.n}` : "–"),
          el("td", {}, strip(value, r))));
      }
    }
    this.measures.replaceChildren(el("h3", {}, "Measures compared with every examination"),
      el("div", { class: "scroll" }, el("table", { class: "metrics" },
        el("thead", {}, el("tr", {}, el("th", {}, "Measure"), el("th", { class: "num" }, "This exam"),
          el("th", { class: "num" }, "Group median"), el("th", { class: "num", title: "1 = highest value" }, "Rank"),
          el("th", {}, "Lowest → highest"))), body)));
  }

  private setMapMode(mode: "coverage" | "depth"): void {
    this.mapMode = mode;
    [...this.mapButtons.children].forEach((b, i) => b.classList.toggle("on", (i === 0) === (mode === "coverage")));
    this.paintMap();
  }

  private paintMap(): void {
    const exam = this.exam, d = state.dataset!;
    if (!exam) return;
    const layer = cellCanvas(d.grid), s = d.settings;
    if (this.mapMode === "coverage") {
      paintCoverage(layer.image, exam.dwell, (i) => exam.dwell[i] > 0, d.grid, rgb(s.missedColour));
      this.mapKey.replaceChildren(...[["#238b45", "examined"], [s.missedColour, "missed"]].map(([c, t]) =>
        el("span", {}, el("i", { class: "square", style: `background:${c}` }), t)));
    } else {
      const colours = { light: rgb(s.levelColours.light), medium: rgb(s.levelColours.medium), deep: rgb(s.levelColours.deep) };
      const px = layer.image.data;
      exam.peak.forEach((f, i) => {
        const c = f >= s.mediumMax ? colours.deep : f >= s.lightMax ? colours.medium : colours.light;
        px[i * 4] = c[0]; px[i * 4 + 1] = c[1]; px[i * 4 + 2] = c[2]; px[i * 4 + 3] = f > 0 ? 215 : 0;
      });
      this.mapKey.replaceChildren(...(["light", "medium", "deep"] as const).map((k) =>
        el("span", {}, el("i", { class: "square", style: `background:${s.levelColours[k]}` }), `${k} (hardest press)`)));
    }
    layer.ctx.putImageData(layer.image, 0, 0);
    this.map.heat = layer.canvas;
    this.map.draw();
  }

  private showCurve(exam: Exam): void {
    const markers = exam.transcript.filter((e) => e.kind in EVENT_COLOURS).map((e) => ({
      time: e.time, colour: EVENT_COLOURS[e.kind], tip: `${clockText(e.time)} ${e.label}${e.where ? ` (${e.where})` : ""}` }));
    this.curve.paint = (ctx, w, h) => paintLine(ctx, w, h, exam.coverageCurve.t, exam.coverageCurve.pct,
      exam.duration, 100, "% covered", "#2f6fb5", markers);
    this.curve.draw();
  }

  private showSaid(exam: Exam): void {
    this.said.hidden = !exam.transcript.length;
    this.said.replaceChildren(el("h3", {}, "What the examiner said"),
      el("p", { class: "hint" }, "From the video transcript. Dashed lines on the coverage chart mark these moments."),
      el("ul", { class: "said-list" }, ...exam.transcript.map((e) => el("li", {},
        el("span", { class: "time" }, clockText(e.time)),
        el("i", { class: "dot", style: `background:${EVENT_COLOURS[e.kind] ?? "#9aa1ab"}` }),
        el("span", {}, el("b", {}, e.label), e.where ? ` – ${e.where}` : "")))));
  }

  onShow(): void { this.map.draw(); this.curve.draw(); }
}
