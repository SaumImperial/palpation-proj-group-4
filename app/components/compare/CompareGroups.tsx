import { useCallback, useEffect, useState } from "react";
import type { Dataset, TableData } from "../../lib/api";
import { GROUP_COLOURS, paintGroupDots } from "../../lib/draw/charts";
import { guard } from "../../lib/log";
import { state } from "../../lib/state";
import ChartCanvas from "../common/ChartCanvas";
import Est, { estimatesFor } from "../common/Estimate";
import type { TabProps } from "../tabs/types";

const BY = [["level", "Experience level"], ["mode", "Mode"]] as const;
const MEASURES = ["coverage_total_pct", "mean_force", "peak_force", "deep_pct", "exam_time_s", "n_presses",
  "press_hop_mm", "revisit_pct"];

/** Each measure as dots, one column per group (experience level or mode), with the group mean. */
export default function CompareGroups({ dataset, active, trim, go }: { dataset: Dataset; active: boolean; trim: boolean; go: TabProps["go"] }) {
  const [table, setTable] = useState<TableData | null>(null);
  const [by, setBy] = useState<(typeof BY)[number][0]>("level");
  const [highlight, setHighlight] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    let current = true;
    guard(async () => { const t = await state.table(); if (current) setTable(t); });
    return () => { current = false; };
  }, [active, trim, dataset]);

  const names = [...new Set((table?.rows ?? []).map((r) => String(r[by] ?? "unknown")))].sort();
  const onlyUnknown = names.length <= 1;
  const infos = MEASURES.map((k) => dataset.catalogue.find((i) => i.key === k)).filter((i) => !!i);

  return (
    <div className="groups-view">
      <div className="toolbar">
        <label>Group by{" "}
          <span className="seg">
            {BY.map(([k, label]) => <button key={k} className={by === k ? "on" : ""} onClick={() => setBy(k)}>{label}</button>)}
          </span>
        </label>
        {onlyUnknown && (
          <span className="hint warn" title="Fill in data/participants.csv and data/exams.csv (see data/README.md)">
            All in one group (&quot;{names[0] ?? "unknown"}&quot;) until data/participants.csv and data/exams.csv are filled in.
          </span>
        )}
        <span className="grow" />
        <button className="primary" disabled={!highlight} onClick={() => highlight && go("review", { id: highlight })}>Open {highlight ?? "it"} in Review</button>
      </div>
      <div className="group-grid">
        {table && infos.map((info) => (
          <GroupChart key={info!.key} table={table} by={by} names={names} info={info!} dataset={dataset}
            highlight={highlight} onPick={(id) => setHighlight((h) => (h === id ? null : id))} />
        ))}
      </div>
    </div>
  );
}

function GroupChart({ table, by, names, info, dataset, highlight, onPick }: {
  table: TableData; by: string; names: string[]; info: Dataset["catalogue"][number]; dataset: Dataset;
  highlight: string | null; onPick: (id: string) => void;
}) {
  const paint = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => paintGroupDots(ctx, w, h,
    names.map((name, gi) => ({
      name, colour: GROUP_COLOURS[gi % GROUP_COLOURS.length],
      dots: table.rows.filter((r) => String(r[by] ?? "unknown") === name && typeof r[info.key] === "number")
        .map((r) => ({ id: String(r.exam_id), value: r[info.key] as number })),
    })), info.unit, info.decimals, highlight), [table, by, names, info, highlight]);
  return (
    <div className="card">
      <div className="card-head"><h3>{info.label}<Est estimates={estimatesFor(dataset, info.key)} /></h3></div>
      <ChartCanvas className="chart fill" paint={paint} onPick={onPick} />
    </div>
  );
}
