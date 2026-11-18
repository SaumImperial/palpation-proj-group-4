// All examinations: every measure in a sortable table, group averages, and pick-two-to-compare.

import { api, MetricInfo, TableData } from "../api";
import { View } from "../app";
import { el, fillSelect, guard } from "../dom";
import { state } from "../state";

type Row = Record<string, string | number | null>;
const INFO: [string, string][] = [["exam_id", "Examination"], ["participant_id", "Participant"], ["level", "Experience"], ["mode", "Mode"]];

export class TableView implements View {
  title = "All examinations";
  el = el("section");
  private data: TableData | null = null;
  private show = el("select", { onchange: () => this.render() });
  private compare = el("button", { class: "primary", disabled: true, onclick: () => this.onCompare(this.picked[0], this.picked[1]) }, "Compare the two selected");
  private open = el("button", { disabled: true, onclick: () => this.onReview(this.picked[0]) }, "Open in review");
  private examBox = el("div", { class: "scroll" });
  private groupBox = el("div", { class: "scroll groups" });
  private sortKey = "exam_id";
  private ascending = true;
  private picked: string[] = [];

  constructor(private onCompare: (a: string, b: string) => void, private onReview: (id: string) => void) {
    const save = el("button", { onclick: () => this.saveCsv() }, "Save table as CSV");
    this.el.append(
      el("div", { class: "toolbar" }, el("label", {}, "Show: ", this.show), this.compare, this.open, save,
        el("span", { class: "hint" }, "Click a column heading to sort. Tick two rows to compare them.")),
      this.examBox, el("h4", {}, "Group averages"), this.groupBox);
  }

  async onData(): Promise<void> {
    this.data = await api.table(state.trim);
    this.picked = [];
    const groups = [...new Set(state.dataset!.catalogue.map((i) => i.group))];
    fillSelect(this.show, [{ value: "main", label: "Main measures" }, ...groups.map((g) => ({ value: g, label: g })),
      { value: "all", label: "Everything" }], this.show.value);
    this.render();
  }

  private columns(): MetricInfo[] {
    const d = state.dataset!, choice = this.show.value;
    if (choice === "main") {
      const keys = ["exam_time_s", "coverage_total_pct", ...d.breasts.map((b) => `coverage_${b.key}_pct`), "mean_force",
        "peak_force", "light_pct", "medium_pct", "deep_pct", "n_presses", ...d.lumps.map((l) => `lump${l.id}_first_s`)];
      return keys.map((k) => d.catalogue.find((i) => i.key === k)!).filter(Boolean);
    }
    return d.catalogue.filter((i) => choice === "all" || i.group === choice);
  }

  private cell(row: Row, info: MetricInfo): HTMLTableCellElement {
    const v = row[info.key];
    const text = typeof v === "number" ? v.toFixed(info.decimals) : info.key.endsWith("_first_s") ? "never" : "–";
    return el("td", { class: "num" }, text);
  }

  private render(): void {
    if (!this.data) return;
    const columns = this.columns();
    const heading = (key: string, label: string, title = "") => el("th", {
      class: "sortable" + (INFO.some(([k]) => k === key) ? "" : " num"), title,
      onclick: () => { this.ascending = this.sortKey === key ? !this.ascending : true; this.sortKey = key; this.render(); },
    }, label + (this.sortKey === key ? (this.ascending ? " ▲" : " ▼") : ""));

    // numbers sort as numbers, "never" (null) always goes last
    const rows = [...this.data.rows].sort((a, b) => {
      const x = a[this.sortKey], y = b[this.sortKey];
      if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;
      const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      return this.ascending ? order : -order;
    });
    const body = el("tbody");
    for (const row of rows) {
      const id = String(row.exam_id);
      const tick = el("input", { type: "checkbox", checked: this.picked.includes(id), onchange: () => this.pick(id, tick.checked) });
      body.append(el("tr", { ondblclick: () => this.onReview(id) }, el("td", {}, tick),
        ...INFO.map(([k]) => el("td", {}, String(row[k] ?? ""))), ...columns.map((i) => this.cell(row, i))));
    }
    const unit = (i: MetricInfo) => (i.unit ? `${i.label} (${i.unit})` : i.label);
    this.examBox.replaceChildren(el("table", { class: "metrics wide" },
      el("thead", {}, el("tr", {}, el("th", {}, ""), ...INFO.map(([k, label]) => heading(k, label)),
        ...columns.map((i) => heading(i.key, unit(i), `${i.group}: ${i.label}`)))), body));

    this.groupBox.replaceChildren(el("table", { class: "metrics wide" },
      el("thead", {}, el("tr", {}, el("th", {}, "Group"), el("th", { class: "num" }, "Examinations"),
        ...columns.map((i) => el("th", { class: "num" }, unit(i))))),
      el("tbody", {}, ...this.data.groups.map((g) => el("tr", {}, el("td", {}, String(g.group)),
        el("td", { class: "num" }, String(g.count)), ...columns.map((i) => this.cell(g, i)))))));
    this.buttons();
  }

  private pick(id: string, on: boolean): void {
    this.picked = on ? [...this.picked, id] : this.picked.filter((p) => p !== id);
    this.buttons();
  }

  private buttons(): void {
    this.compare.disabled = this.picked.length !== 2;
    this.open.disabled = this.picked.length !== 1;
  }

  private saveCsv(): void {
    guard(() => {
      if (!this.data?.rows.length) return;
      const keys = Object.keys(this.data.rows[0]);
      const lines = [keys.join(","), ...this.data.rows.map((r) => keys.map((k) => r[k] ?? "").join(","))];
      const link = el("a", { href: URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" })), download: "all_examinations.csv" });
      link.click();
      URL.revokeObjectURL(link.href);
    });
  }
}
