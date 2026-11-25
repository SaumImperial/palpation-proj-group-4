// A read-only table of measures in columns, with an optional difference column.

import { MetricInfo, Metrics } from "../api";
import { el, formatValue } from "../dom";

export function metricTable(catalogue: MetricInfo[], columns: Record<string, Metrics | null>,
                            difference?: { from: string; to: string; title: string }): HTMLTableElement {
  const heads = ["Measure", ...Object.keys(columns), ...(difference ? [difference.title] : [])];
  const body = el("tbody");
  const groups = [...new Set(catalogue.map((i) => i.group))];
  for (const group of groups) {
    body.append(el("tr", { class: "group" }, el("td", { colSpan: heads.length }, group)));
    for (const info of catalogue.filter((i) => i.group === group)) {
      const row = el("tr", {}, el("td", {}, info.label));
      for (const values of Object.values(columns)) row.append(el("td", { class: "num" }, formatValue(values?.[info.key], info)));
      if (difference) {
        const a = columns[difference.from]?.[info.key], b = columns[difference.to]?.[info.key];
        row.append(el("td", { class: "num" }, formatValue(a == null || b == null ? null : b - a, info, true)));
      }
      body.append(row);
    }
  }
  return el("table", { class: "metrics" },
    el("thead", {}, el("tr", {}, ...heads.map((h, i) => el("th", { class: i ? "num" : "" }, h)))), body);
}
