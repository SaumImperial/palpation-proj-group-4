import { useLayoutEffect, useRef } from "react";
import type { MetricInfo, Metrics } from "../../lib/api";
import { formatValue } from "../../lib/format";

/** Measures in rows, one column per examination, with an optional difference column. */
export default function MetricTable({ catalogue, columns, difference, compact = false }: {
  catalogue: MetricInfo[];
  columns: { key: string; head: string; sub?: string; metrics: Metrics | null }[];
  difference?: { from: number; to: number; title: string };
  compact?: boolean;
}) {
  const groups = [...new Set(catalogue.map((i) => i.group))];
  // section headings stick just below the column headings, so measure how tall those are
  const table = useRef<HTMLTableElement>(null);
  const head = useRef<HTMLTableSectionElement>(null);
  useLayoutEffect(() => {
    const t = table.current, h = head.current;
    if (!t || !h) return;
    const update = () => t.style.setProperty("--head-h", `${h.getBoundingClientRect().height}px`);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(h);
    return () => observer.disconnect();
  }, []);
  const span = 1 + columns.length + (difference ? 1 : 0);
  return (
    <table ref={table} className={`metrics${compact ? " compact" : ""}`}>
      <thead ref={head}>
        <tr>
          <th>Measure{compact && <small className="est-note" title="Some measures depend on estimated values: see Estimated values at the top right.">some are estimates, see top right</small>}</th>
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
                <td className="label">{info.label}</td>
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
