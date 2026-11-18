// Summary of one examination: every measure, the coverage map, feedback tips and the PDF report.

import { api, Metrics } from "../api";
import { View } from "../app";
import { cellCanvas, paintCoverage, rgb } from "../colours";
import { el, fillSelect, guard } from "../dom";
import { state } from "../state";
import { MapView } from "../widgets/mapView";
import { metricTable } from "../widgets/metricTable";

export class SummaryView implements View {
  title = "Summary and report";
  el = el("section");
  private select = el("select", { class: "exam-select", onchange: () => guard(() => this.refresh()) });
  private tableBox = el("div", { class: "scroll" });
  private map = new MapView("Coverage: green = examined, blue = missed");
  private tips = el("ul", { class: "tips" });
  private report = el("a", { class: "button primary", target: "_blank" }, "Download PDF report");

  /** `reference` supplies the senior average (a teaching extra); without it the column is left out. */
  constructor(private reference?: () => Promise<Metrics | null>) {
    this.map.showLumps = true;
    this.el.append(
      el("div", { class: "toolbar" }, el("label", {}, "Examination: ", this.select), this.report),
      el("div", { class: "body" }, this.tableBox,
        el("div", { class: "summary-side" }, this.map.el, el("h4", {}, "Feedback"), this.tips)));
  }

  showExam(id: string): void {
    this.select.value = id;
    guard(() => this.refresh());
  }

  async onData(): Promise<void> {
    const d = state.dataset!;
    this.map.setScene(d, state.surface);
    fillSelect(this.select, d.exams.map((e) => ({ value: e.id, label: e.title })), this.select.value);
    await this.refresh();
  }

  private async refresh(): Promise<void> {
    const d = state.dataset!, id = this.select.value;
    const [exam, reference] = await Promise.all([state.exam(id), this.reference?.() ?? null]);
    if (id !== this.select.value) return;
    const columns: Record<string, Metrics | null> = { "This examination": exam.metrics };
    if (this.reference) columns["Senior average"] = reference;
    this.tableBox.replaceChildren(metricTable(d.catalogue, columns,
      this.reference ? { from: "Senior average", to: "This examination", title: "Difference" } : undefined));
    const layer = cellCanvas(d.grid);
    paintCoverage(layer.image, exam.dwell, (i) => exam.dwell[i] > 0, d.grid, rgb(d.settings.missedColour));
    layer.ctx.putImageData(layer.image, 0, 0);
    this.map.heat = layer.canvas;
    this.map.draw();
    this.tips.replaceChildren(...exam.tips.map((t) => el("li", {}, t)));
    this.report.href = api.reportUrl(id, state.trim);
  }

  onShow(): void { this.map.draw(); }
}
