import { useCallback, useEffect, useState } from "react";
import { api, Dataset, MetricInfo, Styles, TableData } from "../../lib/api";
import { GROUP_COLOURS, paintBars, paintScatter } from "../../lib/draw/charts";
import { downloadCsv, formatValue, median } from "../../lib/format";
import { guard } from "../../lib/log";
import { state } from "../../lib/state";
import { SkillCard, StrokeCard, TranscriptCard } from "../analysis/MlCards";
import ChartCanvas from "../common/ChartCanvas";
import type { TabProps } from "./types";

const NO_GROUP = "#9aa1ab";
const withUnit = (i: MetricInfo) => (i.unit ? `${i.label} (${i.unit})` : i.label);

/** A measure picker grouped by topic, short enough to sit in a card heading. */
function MeasureSelect({ dataset, value, onChange, title }: {
  dataset: Dataset; value: string; onChange: (key: string) => void; title?: string;
}) {
  const options = dataset.catalogue.filter((i) => i.group !== "Data quality");
  const groups = [...new Set(options.map((i) => i.group))];
  return (
    <select className="measure-select" value={value} onChange={(e) => onChange(e.target.value)} title={title}>
      {groups.map((g) => (
        <optgroup key={g} label={g}>
          {options.filter((i) => i.group === g).map((i) => <option key={i.key} value={i.key}>{i.label}</option>)}
        </optgroup>
      ))}
    </select>
  );
}

/** Every examination together: one measure as bars, two as a scatter, technique styles, and a ranking. */
export default function AnalysisTab({ active, dataset, trim, go }: TabProps) {
  const [table, setTable] = useState<TableData | null>(null);
  const [styles, setStyles] = useState<Styles | null>(null);
  const [measure, setMeasure] = useState("coverage_total_pct");
  const [xKey, setXKey] = useState("exam_time_s");
  const [yKey, setYKey] = useState("coverage_total_pct");
  const [highlight, setHighlight] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    let current = true;
    guard(async () => {
      const [t, st] = await Promise.all([state.table(), api.styles(trim)]);
      if (current) { setTable(t); setStyles(st); }
    });
    return () => { current = false; };
  }, [active, trim, dataset]);

  const info = (key: string) => dataset.catalogue.find((i) => i.key === key) ?? dataset.catalogue[0];
  const groupOf = (id: string) => styles?.points.find((p) => p.id === id)?.group ?? null;
  const colour = (id: string) => { const g = groupOf(id); return g == null ? NO_GROUP : GROUP_COLOURS[g % GROUP_COLOURS.length]; };
  const value = (id: string, key: string) => { const v = table?.rows.find((r) => r.exam_id === id)?.[key]; return typeof v === "number" ? v : null; };
  const pick = (id: string) => setHighlight((h) => (h === id ? null : id));

  const ids = table?.rows.map((r) => String(r.exam_id)) ?? [];
  const mi = info(measure), xi = info(xKey), yi = info(yKey);
  const sorted = ids.map((id) => ({ id, value: value(id, mi.key) })).sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity));
  const mid = median(sorted.map((x) => x.value).filter((v): v is number => v != null));

  /* eslint-disable react-hooks/exhaustive-deps */
  const bars = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) =>
    paintBars(ctx, w, h, sorted.map((x) => ({ id: x.id, label: x.id, value: x.value, colour: colour(x.id) })),
      withUnit(mi), mi.decimals, highlight, mid), [table, styles, measure, highlight]);
  const scatter = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => {
    const dots = ids.map((id) => ({ id, label: id, x: value(id, xi.key), y: value(id, yi.key), colour: colour(id) }))
      .filter((d): d is { id: string; label: string; x: number; y: number; colour: string } => d.x != null && d.y != null);
    return paintScatter(ctx, w, h, dots, withUnit(xi), withUnit(yi), highlight, [xi.decimals, yi.decimals]);
  }, [table, styles, xKey, yKey, highlight]);
  const styleMap = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => {
    if (!styles) return [];
    const dots = styles.points.map((p) => ({ id: p.id, label: p.id, x: p.x, y: p.y, colour: GROUP_COLOURS[p.group % GROUP_COLOURS.length] }));
    const [ax, ay] = styles.axes ?? ["", ""];
    return paintScatter(ctx, w, h, dots, `→ ${ax}`, `→ ${ay}`, highlight, [1, 1]);
  }, [styles, highlight]);
  /* eslint-enable react-hooks/exhaustive-deps */

  const saveCsv = () => {
    if (!table?.rows.length) return;
    const keys = Object.keys(table.rows[0]);
    const names = new Map(styles?.groups.map((g) => [g.id, g.name]) ?? []);
    downloadCsv("palpation_analysis.csv", [...keys, "technique_style"], table.rows.map((r) => {
      const g = groupOf(String(r.exam_id));
      return [...keys.map((k) => r[k]), g == null ? "" : names.get(g)];
    }));
  };

  const names = new Map(styles?.groups.map((g) => [g.id, g.name]) ?? []);
  return (
    <section className="view">
      <div className="toolbar">
        <span className="picked">{highlight ? `Highlighted: ${highlight}` : "Click any examination to highlight it everywhere."}</span>
        <span className="grow" />
        <button className="primary" disabled={!highlight} onClick={() => highlight && go("report", { id: highlight })}>Open its report</button>
        <button onClick={saveCsv}>Export CSV</button>
      </div>
      {table && styles && (
        <div className="analysis-grid">
          <div className="card">
            <div className="card-head">
              <h3>One measure, every examination</h3>
              <MeasureSelect dataset={dataset} value={measure} onChange={setMeasure} />
            </div>
            <ChartCanvas className="chart tall" paint={bars} onPick={pick} />
            <p className="hint">Bars are coloured by technique style. The dashed line is the median. Click a bar to highlight it.</p>
          </div>
          <div className="card">
            <div className="card-head">
              <h3>Two measures</h3>
              <label>across <MeasureSelect dataset={dataset} value={xKey} onChange={setXKey} title="Horizontal axis" /></label>
              <label>up <MeasureSelect dataset={dataset} value={yKey} onChange={setYKey} title="Vertical axis" /></label>
            </div>
            <ChartCanvas className="chart tall" paint={scatter} onPick={pick} />
          </div>
          <div className="card">
            <div className="card-head"><h3>Technique styles</h3></div>
            <div className="styles-row">
              <ChartCanvas className="chart tall" paint={styleMap} onPick={pick} />
              <div className="style-list">
                {styles.groups.map((g) => (
                  <div key={g.id} className="style">
                    <div><i className="dot big" style={{ background: GROUP_COLOURS[g.id % GROUP_COLOURS.length] }} /><b>{g.name}</b></div>
                    <small>Also: {g.traits[2] ?? ""}</small>
                    <div className="chips">
                      {g.members.map((m) => (
                        <button key={m} className={`chip${m === highlight ? " on" : ""}`} onClick={() => pick(m)}>{m}</button>
                      ))}
                    </div>
                  </div>
                ))}
                {styles.leftOut.length > 0 && (
                  <p className="hint">Left out: {styles.leftOut.join(", ")} (too few presses recorded, probably a sensor fault).</p>
                )}
                <p className="hint">
                  Found by clustering {styles.features.length} technique measures (k-means on standardised values). No
                  experience labels were used, so the styles describe how people examined, not how good they are.
                </p>
              </div>
            </div>
          </div>
          <div className="card">
            <div className="card-head"><h3>Ranking</h3></div>
            <div className="scroll">
              <table className="metrics">
                <thead>
                  <tr><th className="num">#</th><th>Examination</th><th className="num">{mi.label}</th><th>Technique style</th></tr>
                </thead>
                <tbody>
                  {sorted.map((x, i) => {
                    const g = groupOf(x.id);
                    return (
                      <tr key={x.id} className={x.id === highlight ? "on" : ""} onClick={() => pick(x.id)}>
                        <td className="num">{i + 1}</td><td>{x.id}</td>
                        <td className="num">{formatValue(x.value, mi)}</td>
                        <td><i className="dot" style={{ background: colour(x.id) }} />{g == null ? "left out" : names.get(g) ?? ""}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
          <StrokeCard active={active} dataset={dataset} trim={trim} highlight={highlight} onPick={pick} />
          <SkillCard active={active} dataset={dataset} trim={trim} />
          <TranscriptCard active={active} dataset={dataset} />
        </div>
      )}
    </section>
  );
}
