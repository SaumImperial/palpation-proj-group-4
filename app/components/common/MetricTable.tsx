import type { Dataset, MetricInfo, Metrics } from "../../lib/api";
import Est, { estimatesFor } from "./Estimate";
import { formatValue } from "../../lib/format";

/** Measures in rows, one column per examination, with an optional difference column. */
export default function MetricTable({ dataset, catalogue, columns, difference, compact = false }: {
  dataset: Dataset;
  catalogue: MetricInfo[];
  columns: { key: string; head: string; sub?: string; metrics: Metrics | null }[];
  difference?: { from: number; to: number; title: string };
  compact?: boolean;
}) {
  const groups = [...new Set(catalogue.map((i) => i.group))];
  const span = 1 + columns.length + (difference ? 1 : 0);
  return (
    <table className={`metrics${compact ? " compact" : ""}`}>
      <thead>
        <tr>
          <th>Measure</th>
          {columns.map((c) => <th key={c.key} className="num">{c.head}{c.sub && <><br /><small>{c.sub}</small></>}</th>)}
          {difference && <th className="num">{difference.title}</th>}
        </tr>
      </thead>
      <tbody>
        {groups.map((group) => [
          <tr key={group} className="group"><td colSpan={span}>{group}</td></tr>,
          ...catalogue.filter((i) => i.group === group).map((info) => {
            const a = difference ? columns[difference.from]?.metrics?.[info.key] : null;
            const b = difference ? columns[difference.to]?.metrics?.[info.key] : null;
            return (
              <tr key={info.key}>
                <td className="label">{info.label}<Est estimates={estimatesFor(dataset, info.key)} /></td>
                {columns.map((c) => <td key={c.key} className="num">{formatValue(c.metrics?.[info.key], info)}</td>)}
                {difference && <td className="num">{formatValue(a == null || b == null ? null : b - a, info, true)}</td>}
              </tr>
            );
          }),
        ])}
      </tbody>
    </table>
  );
}
