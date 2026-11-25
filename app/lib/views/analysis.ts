// Analysis across every examination: one measure as bars, any two as a scatter,
// technique styles found by clustering, and a ranking table.

import { api, MetricInfo, Styles, TableData } from "../api";
import { View } from "../view";
import { el, fillSelect, formatValue, guard } from "../dom";
import { state } from "../state";
import { Chart, GROUP_COLOURS, paintBars, paintScatter } from "../widgets/charts";

const NO_GROUP = "#9aa1ab";

export class AnalysisView implements View {
  title = "Analysis";
  el = el("section");
  private measure = el("select", { onchange: () => this.render() });
  private xPick = el("select", { onchange: () => this.render() });
  private yPick = el("select", { onchange: () => this.render() });
  private bars = new Chart("chart tall");
  private scatter = new Chart("chart tall");
  private styleMap = new Chart("chart tall");
  private styleList = el("div", { class: "style-list" });
  private ranking = el("div", { class: "scroll" });
  private picked = el("span", { class: "picked" }, "Click any examination to highlight it everywhere.");
  private openReport = el("button", { class: "primary", disabled: true, onclick: () => this.highlight && this.onReport(this.highlight) }, "Open its report");
  private table: TableData | null = null;
  private styles: Styles | null = null;
  private highlight: string | null = null;

  constructor(private onReport: (id: string) => void) {
    const save = el("button", { onclick: () => this.saveCsv() }, "Export CSV");
    for (const chart of [this.bars, this.scatter, this.styleMap]) chart.onPick = (id) => this.pick(id);
    this.el.append(
      el("div", { class: "toolbar" }, this.picked, el("span", { class: "grow" }), this.openReport, save),
      el("div", { class: "analysis-grid" },
        el("div", { class: "card" }, el("div", { class: "card-head" }, el("h3", {}, "One measure, every examination"), this.measure),
          this.bars.el, el("p", { class: "hint" }, "Bars are coloured by technique style. The dashed line is the median.")),
        el("div", { class: "card" }, el("div", { class: "card-head" }, el("h3", {}, "Two measures"),
          el("label", {}, "across ", this.xPick), el("label", {}, "up ", this.yPick)), this.scatter.el),
        el("div", { class: "card" }, el("div", { class: "card-head" }, el("h3", {}, "Technique styles")),
          el("div", { class: "styles-row" }, this.styleMap.el, this.styleList)),
        el("div", { class: "card" }, el("div", { class: "card-head" }, el("h3", {}, "Ranking")), this.ranking)));
  }

  async onData(): Promise<void> {
    const [table, styles] = await Promise.all([state.table(), api.styles(state.trim)]);
    this.table = table;
    this.styles = styles;
    const options = state.dataset!.catalogue.filter((i) => i.group !== "Data quality")
      .map((i) => ({ value: i.key, label: `${i.group}: ${i.label}` }));
    fillSelect(this.measure, options, this.measure.value || "coverage_total_pct");
    fillSelect(this.xPick, options, this.xPick.value || "exam_time_s");
    fillSelect(this.yPick, options, this.yPick.value || "coverage_total_pct");
    this.render();
  }

  onShow(): void { this.render(); }

  private info(key: string): MetricInfo { return state.dataset!.catalogue.find((i) => i.key === key)!; }

  private groupOf(id: string): number | null { return this.styles?.points.find((p) => p.id === id)?.group ?? null; }

  private colour(id: string): string { const g = this.groupOf(id); return g == null ? NO_GROUP : GROUP_COLOURS[g % GROUP_COLOURS.length]; }

  private value(id: string, key: string): number | null {
    const v = this.table?.rows.find((r) => r.exam_id === id)?.[key];
    return typeof v === "number" ? v : null;
  }

  private pick(id: string): void {
    this.highlight = this.highlight === id ? null : id;
    this.picked.textContent = this.highlight ? `Highlighted: ${this.highlight}` : "Click any examination to highlight it everywhere.";
    this.openReport.disabled = !this.highlight;
    this.render();
  }

  private render(): void {
    if (!this.table || !this.styles) return;
    const ids = this.table.rows.map((r) => String(r.exam_id));
    const key = this.measure.value, info = this.info(key);
    const unit = (i: MetricInfo) => (i.unit ? `${i.label} (${i.unit})` : i.label);

    const sorted = ids.map((id) => ({ id, value: this.value(id, key) }))
      .sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity));
    const known = sorted.map((s) => s.value).filter((v): v is number => v != null).sort((a, b) => a - b);
    const median = known.length ? (known.length % 2 ? known[(known.length - 1) / 2] : (known[known.length / 2 - 1] + known[known.length / 2]) / 2) : null;
    this.bars.paint = (ctx, w, h) => paintBars(ctx, w, h,
      sorted.map((s) => ({ id: s.id, label: s.id, value: s.value, colour: this.colour(s.id) })), unit(info), info.decimals, this.highlight, median);
    this.bars.draw();

    const xi = this.info(this.xPick.value), yi = this.info(this.yPick.value);
    const dots = ids.map((id) => ({ id, label: id, x: this.value(id, xi.key), y: this.value(id, yi.key), colour: this.colour(id) }))
      .filter((d): d is { id: string; label: string; x: number; y: number; colour: string } => d.x != null && d.y != null);
    this.scatter.paint = (ctx, w, h) => paintScatter(ctx, w, h, dots, unit(xi), unit(yi), this.highlight, [xi.decimals, yi.decimals]);
    this.scatter.draw();

    this.renderStyles();
    this.renderRanking(sorted, info);
  }

  private renderStyles(): void {
    const s = this.styles!;
    const dots = s.points.map((p) => ({ id: p.id, label: p.id, x: p.x, y: p.y, colour: GROUP_COLOURS[p.group % GROUP_COLOURS.length] }));
    const [ax, ay] = s.axes ?? ["", ""];
    this.styleMap.paint = (ctx, w, h) => paintScatter(ctx, w, h, dots, `→ ${ax}`, `→ ${ay}`, this.highlight, [1, 1]);
    this.styleMap.draw();
    this.styleList.replaceChildren(...[
      ...s.groups.map((g) => el("div", { class: "style" },
        el("div", {}, el("i", { class: "dot big", style: `background:${GROUP_COLOURS[g.id % GROUP_COLOURS.length]}` }), el("b", {}, g.name)),
        el("small", {}, `Also: ${g.traits[2] ?? ""}`),
        el("div", { class: "chips" }, ...g.members.map((m) => el("button", {
          class: "chip" + (m === this.highlight ? " on" : ""), onclick: () => this.pick(m) }, m))))),
      s.leftOut.length ? el("p", { class: "hint" }, `Left out: ${s.leftOut.join(", ")} (too few presses recorded, probably a sensor fault).`) : null,
      el("p", { class: "hint" }, `Found by clustering ${s.features.length} technique measures (k-means on standardised values). `
        + "No experience labels were used, so the styles describe how people examined, not how good they are."),
    ].filter((n): n is NonNullable<typeof n> => n !== null));
  }

  private renderRanking(sorted: { id: string; value: number | null }[], info: MetricInfo): void {
    const names = new Map(this.styles!.groups.map((g) => [g.id, g.name]));
    this.ranking.replaceChildren(el("table", { class: "metrics" },
      el("thead", {}, el("tr", {}, el("th", { class: "num" }, "#"), el("th", {}, "Examination"),
        el("th", { class: "num" }, info.label), el("th", {}, "Technique style"))),
      el("tbody", {}, ...sorted.map((s, i) => {
        const g = this.groupOf(s.id);
        return el("tr", { class: s.id === this.highlight ? "on" : "", onclick: () => this.pick(s.id) },
          el("td", { class: "num" }, String(i + 1)), el("td", {}, s.id),
          el("td", { class: "num" }, formatValue(s.value, info)),
          el("td", {}, el("i", { class: "dot", style: `background:${this.colour(s.id)}` }), g == null ? "left out" : names.get(g) ?? ""));
      }))));
  }

  private saveCsv(): void {
    guard(() => {
      if (!this.table?.rows.length) return;
      const keys = Object.keys(this.table.rows[0]);
      const names = new Map(this.styles?.groups.map((g) => [g.id, g.name]) ?? []);
      const style = (id: string) => { const g = this.groupOf(id); return g == null ? "" : `"${names.get(g)}"`; };
      const lines = [[...keys, "technique_style"].join(","),
        ...this.table.rows.map((r) => [...keys.map((k) => r[k] ?? ""), style(String(r.exam_id))].join(","))];
      const link = el("a", { href: URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" })), download: "palpation_analysis.csv" });
      link.click();
      URL.revokeObjectURL(link.href);
    });
  }
}
