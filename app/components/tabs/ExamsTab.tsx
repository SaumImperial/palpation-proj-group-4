import { useEffect, useState } from "react";
import type { MetricInfo, TableData } from "../../lib/api";
import { downloadCsv } from "../../lib/format";
import { guard } from "../../lib/log";
import { state } from "../../lib/state";
import Est, { estimatesFor } from "../common/Estimate";
import type { TabProps } from "./types";

type Row = TableData["rows"][number];
const INFO: [string, string][] = [["exam_id", "Exam"], ["participant_id", "Participant"], ["level", "Experience"], ["mode", "Mode"]];

function cell(row: Row, info: MetricInfo): string {
  const v = row[info.key];
  return typeof v === "number" ? v.toFixed(info.decimals) : info.key.endsWith("_first_s") ? "never" : "–";
}

/** Column heading on up to two lines: the measure, then its unit. */
function Heading({ info, dataset }: { info: MetricInfo; dataset: TabProps["dataset"] }) {
  return <>{info.label}{info.unit && <small> ({info.unit})</small>}<Est estimates={estimatesFor(dataset, info.key)} /></>;
}

/** Every examination's measures in one sortable table, averages by group, and pick some to compare. */
export default function ExamsTab({ active, dataset, trim, go }: TabProps) {
  const [data, setData] = useState<TableData | null>(null);
  const [show, setShow] = useState("main");
  const [sortKey, setSortKey] = useState("exam_id");
  const [ascending, setAscending] = useState(true);
  const [picked, setPicked] = useState<string[]>([]);

  useEffect(() => {
    if (!active) return;
    let current = true;
    guard(async () => { const t = await state.table(); if (current) { setData(t); setPicked([]); } });
    return () => { current = false; };
  }, [active, trim, dataset]);

  const groups = [...new Set(dataset.catalogue.map((i) => i.group))];
  const columns: MetricInfo[] = show === "main"
    ? ["exam_time_s", "coverage_total_pct", ...dataset.breasts.map((b) => `coverage_${b.key}_pct`), "mean_force",
      "peak_force", "light_pct", "medium_pct", "deep_pct", "n_presses", ...dataset.lumps.map((l) => `lump${l.id}_first_s`)]
      .map((k) => dataset.catalogue.find((i) => i.key === k)).filter((i): i is MetricInfo => !!i)
    : dataset.catalogue.filter((i) => show === "all" || i.group === show);

  const sortBy = (key: string) => { setAscending(sortKey === key ? !ascending : true); setSortKey(key); };
  // numbers sort as numbers, "never" (null) always goes last
  const rows = [...(data?.rows ?? [])].sort((a, b) => {
    const x = a[sortKey], y = b[sortKey];
    if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;
    const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
    return ascending ? order : -order;
  });
  const arrow = (key: string) => (sortKey === key ? (ascending ? " ▲" : " ▼") : "");

  // a category (experience, mode) only says something if it splits the examinations into more than one group
  const averages = data?.groups ?? [];
  const useful = (category: string) => averages.filter((g) => g.category === category).length > 1;
  const shownAverages = averages.filter((g) => g.category === "All" || useful(String(g.category)));
  const hiddenCategories = ["Experience", "Mode"].filter((c) => !useful(c));

  return (
    <section className="view">
      <div className="toolbar">
        <label>Show:{" "}
          <select value={show} onChange={(e) => setShow(e.target.value)}>
            <option value="main">Main measures</option>
            {groups.map((g) => <option key={g} value={g}>{g}</option>)}
            <option value="all">Everything</option>
          </select>
        </label>
        <button className="primary" disabled={picked.length < 2 || picked.length > 4} onClick={() => go("compare", { ids: picked })}>
          Compare selected
        </button>
        <button disabled={picked.length !== 1} onClick={() => go("review", { id: picked[0] })}>Open in review</button>
        <button onClick={() => data?.rows.length && downloadCsv("all_examinations.csv", Object.keys(data.rows[0]),
          data.rows.map((r) => Object.keys(data.rows[0]).map((k) => r[k])))}>Save table as CSV</button>
        <span className="hint">Click a column heading to sort. Tick 2 to 4 rows to compare them. Double-click a row to review it.</span>
      </div>
      <div className="scroll">
        <table className="metrics wide">
          <thead>
            <tr>
              <th />
              {INFO.map(([k, label]) => <th key={k} className="sortable" onClick={() => sortBy(k)}>{label}{arrow(k)}</th>)}
              {columns.map((i) => (
                <th key={i.key} className="sortable num" title={`${i.group}: ${i.label}`} onClick={() => sortBy(i.key)}>
                  <Heading info={i} dataset={dataset} />{arrow(i.key)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const id = String(row.exam_id);
              return (
                <tr key={id} className={picked.includes(id) ? "on" : ""} onDoubleClick={() => go("review", { id })}>
                  <td><input type="checkbox" checked={picked.includes(id)}
                    onChange={(e) => setPicked(e.target.checked ? [...picked, id] : picked.filter((p) => p !== id))} /></td>
                  {INFO.map(([k]) => <td key={k}>{String(row[k] ?? "")}</td>)}
                  {columns.map((i) => <td key={i.key} className="num">{cell(row, i)}</td>)}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="averages-head">
        <h4>Averages by group</h4>
        <span className="hint">
          Each row is the average of every examination in that group, so you can see what is typical, and later compare
          juniors with seniors.
          {hiddenCategories.length > 0 && ` Averages by ${hiddenCategories.join(" and ").toLowerCase()} appear once the data
          folder says who is junior or senior and which mode each recording is (participants.csv and exams.csv, see
          data/README.md).`}
        </span>
      </div>
      <div className="scroll groups">
        <table className="metrics wide">
          <thead>
            <tr>
              <th>Group</th><th className="num">Exams</th>
              {columns.map((i) => <th key={i.key} className="num"><Heading info={i} dataset={dataset} /></th>)}
            </tr>
          </thead>
          <tbody>
            {shownAverages.map((g) => (
              <tr key={`${g.category}:${g.group}`}>
                <td>{g.category === "All" ? g.group : `${g.category}: ${g.group}`}</td>
                <td className="num">{g.count}</td>
                {columns.map((i) => <td key={i.key} className="num">{cell(g, i)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
