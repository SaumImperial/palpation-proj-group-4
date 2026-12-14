import { useCallback, useEffect, useMemo, useState } from "react";
import { api, asPath, Exam, IdealPath, LearnedRoute, Motifs, TableData, TranscriptEvent } from "../../lib/api";
import { cellCanvas, paintCoverage, rgb } from "../../lib/colours";
import { paintLine } from "../../lib/draw/charts";
import { clockText, formatValue, median } from "../../lib/format";
import { guard } from "../../lib/log";
import { state } from "../../lib/state";
import ChartCanvas from "../common/ChartCanvas";
import ExamSelect, { keepOrFirst } from "../common/ExamSelect";
import { ghostPath } from "../common/ExamPane";
import MapCanvas from "../common/MapCanvas";
import { MOTIF_COLOURS, PATTERN_WORDS } from "../../lib/draw/paths";
import type { TabProps } from "./types";

const EVENT_COLOURS: Record<string, string> = { lump_reported: "#7b1fa2", side_switch: "#2f6fb5", exam_start: "#2e7d32", exam_end: "#2e7d32" };

interface Rank { rank: number; n: number; median: number; min: number; max: number }

function rankOf(table: TableData, id: string, key: string): Rank | null {
  const values = table.rows.map((r) => r[key]).filter((v): v is number => typeof v === "number");
  const mine = table.rows.find((r) => r.exam_id === id)?.[key];
  if (typeof mine !== "number" || !values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  return { rank: values.filter((v) => v > mine).length + 1, n: values.length, median: median(values)!,
           min: sorted[0], max: sorted[sorted.length - 1] };
}

/** A small bar showing where this value sits between the lowest and highest examination. */
function Strip({ value, r }: { value: number | null | undefined; r: Rank | null }) {
  if (value == null || !r || r.max <= r.min) return <span className="strip empty" />;
  const at = (v: number) => `${(100 * (v - r.min)) / (r.max - r.min)}%`;
  return (
    <span className="strip" title="lowest to highest of all examinations">
      <i className="median" style={{ left: at(r.median) }} /><i className="me" style={{ left: at(value) }} />
    </span>
  );
}

/** One examination's report: checklist, every measure against the group, maps, coverage over time, feedback, transcript, PDFs. */
export default function ReportTab({ active, dataset, surface, trim, request }: TabProps) {
  const s = dataset.settings;
  const [examId, setExamId] = useState(() => keepOrFirst(dataset, ""));
  const [exam, setExam] = useState<Exam | null>(null);
  const [table, setTable] = useState<TableData | null>(null);
  const [transcript, setTranscript] = useState<TranscriptEvent[]>([]);
  const [mapMode, setMapMode] = useState<"coverage" | "depth">("coverage");
  const [pathMode, setPathMode] = useState<"ideal" | "learned">("ideal");
  const [routes, setRoutes] = useState<{ ideal: IdealPath; learned: LearnedRoute } | null>(null);
  const [motifs, setMotifs] = useState<Motifs | null>(null);

  useEffect(() => { if (request?.id) setExamId(request.id); }, [request]);
  useEffect(() => { setExamId((id) => keepOrFirst(dataset, id)); }, [dataset]);
  useEffect(() => {
    if (!active || !examId) return;
    let current = true;
    guard(async () => {
      const [e, t, said] = await Promise.all([state.exam(examId), state.table(), api.transcript(examId, trim)]);
      if (current) { setExam(e); setTable(t); setTranscript(said); }
    });
    return () => { current = false; };
  }, [active, examId, trim, dataset]);

  // the same for every examination: fetched once per data and trim setting
  useEffect(() => {
    if (!active) return;
    let current = true;
    guard(async () => {
      const [ideal, learned] = await Promise.all([api.idealPath(), api.learnedRoute(trim)]);
      if (current) setRoutes({ ideal, learned });
      const sim = await api.similarity(trim);
      if (current) setMotifs(sim.motifs);
    });
    return () => { current = false; };
  }, [active, trim, dataset]);

  const theirs = useMemo(() => ghostPath(exam, s.contactForce), [exam, s.contactForce]);

  const heat = useMemo(() => {
    if (!exam) return null;
    const layer = cellCanvas(dataset.grid);
    if (mapMode === "coverage") {
      paintCoverage(layer.image, exam.dwell, (i) => exam.dwell[i] > 0, dataset.grid, rgb(s.missedColour));
    } else {
      const colours = { light: rgb(s.levelColours.light), medium: rgb(s.levelColours.medium), deep: rgb(s.levelColours.deep) };
      const px = layer.image.data;
      exam.peak.forEach((f, i) => {
        const c = f >= s.mediumMax ? colours.deep : f >= s.lightMax ? colours.medium : colours.light;
        px[i * 4] = c[0]; px[i * 4 + 1] = c[1]; px[i * 4 + 2] = c[2]; px[i * 4 + 3] = f > 0 ? 215 : 0;
      });
    }
    layer.ctx.putImageData(layer.image, 0, 0);
    return layer.canvas;
  }, [exam, mapMode, dataset, s]);

  const curve = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => {
    if (!exam) return [];
    const markers = transcript.filter((e) => e.kind in EVENT_COLOURS).map((e) => ({
      time: e.time, colour: EVENT_COLOURS[e.kind], tip: `${clockText(e.time)} ${e.label}${e.where ? ` (${e.where})` : ""}` }));
    return paintLine(ctx, w, h, exam.coverageCurve.t, exam.coverageCurve.pct, exam.duration, 100, "% covered", "#2f6fb5", markers);
  }, [exam, transcript]);

  const ready = exam && table && exam.id === examId;
  const passed = exam ? exam.checklist.filter((c) => c.passed).length : 0;
  const coverage = ready ? rankOf(table, exam.id, "coverage_total_pct") : null;
  const groups = [...new Set(dataset.catalogue.map((i) => i.group))];

  return (
    <section className="view">
      <div className="toolbar">
        <ExamSelect dataset={dataset} value={examId} onChange={setExamId} label="Examination" />
        <span className="grow" />
        {/* "download", not a new tab: the desktop app sends new tabs to the web browser, which is not signed in */}
        <a className="button" href={api.allReportsUrl(trim)} download title="Every examination's report in one zip file">Download all reports</a>
        <a className="button primary" href={api.reportUrl(examId, trim)} download>Download PDF report</a>
      </div>
      {ready && (
        <div className="report-grid">
          <div className="report-col">
            <div className="card score">
              <div className="score-big"><b>{passed}</b><span> / {exam.checklist.length}</span><small>checklist points met</small></div>
              <ul className="checks">
                {exam.checklist.map((c) => (
                  <li key={c.label} className={c.passed ? "pass" : "fail"}>
                    <i>{c.passed ? "✓" : "✗"}</i><div><b>{c.label}</b><small>{c.detail}</small></div>
                  </li>
                ))}
              </ul>
              {coverage && <p className="hint">Coverage ranks {coverage.rank} of {coverage.n} examinations in this study.</p>}
            </div>
            <div className="card measures">
              <h3>Measures compared with every examination</h3>
              <div className="scroll">
                <table className="metrics">
                  <thead>
                    <tr><th>Measure</th><th className="num">This exam</th><th className="num">Group median</th>
                      <th className="num" title="1 = highest value">Rank</th><th>Lowest → highest</th></tr>
                  </thead>
                  <tbody>
                    {groups.map((group) => [
                      <tr key={group} className="group"><td colSpan={5}>{group}</td></tr>,
                      ...dataset.catalogue.filter((i) => i.group === group).map((info) => {
                        const value = exam.metrics[info.key], r = rankOf(table, exam.id, info.key);
                        return (
                          <tr key={info.key}>
                            <td>{info.label}</td>
                            <td className="num strong">{formatValue(value, info)}</td>
                            <td className="num">{r ? formatValue(r.median, info) : "–"}</td>
                            <td className="num">{r ? `${r.rank} of ${r.n}` : "–"}</td>
                            <td><Strip value={value} r={r} /></td>
                          </tr>
                        );
                      }),
                    ])}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
          <div className="report-col">
            <div className="card map-card">
              <div className="card-head">
                <h3>Where they examined</h3>
                <div className="seg">
                  <button className={mapMode === "coverage" ? "on" : ""} onClick={() => setMapMode("coverage")}>Coverage</button>
                  <button className={mapMode === "depth" ? "on" : ""} onClick={() => setMapMode("depth")}>Pressure depth</button>
                </div>
              </div>
              <MapCanvas dataset={dataset} surface={surface} heat={heat} showLumps />
              <div className="legend">
                {mapMode === "coverage"
                  ? [["#238b45", "examined"], [s.missedColour, "missed"]].map(([c, t]) =>
                    <span key={t}><i className="square" style={{ background: c }} />{t}</span>)
                  : (["light", "medium", "deep"] as const).map((k) =>
                    <span key={k}><i className="square" style={{ background: s.levelColours[k] }} />{k} (hardest press)</span>)}
              </div>
            </div>
            <div className="card map-card">
              <div className="card-head">
                <h3>Search path</h3>
                <div className="seg">
                  <button className={pathMode === "ideal" ? "on" : ""} onClick={() => setPathMode("ideal")}>Against the ideal</button>
                  <button className={pathMode === "learned" ? "on" : ""} onClick={() => setPathMode("learned")}>Learnt route</button>
                </div>
              </div>
              {pathMode === "ideal" ? (
                <div className="path-text">
                  <p title="The same label as in Analysis → Paths">Pattern: <b className="pattern">{exam.pattern ? PATTERN_WORDS[exam.pattern] ?? exam.pattern : "–"}</b></p>
                  <p className="path-stats">
                    {([["path_efficiency_pct", "path efficiency"], ["strip_order_pct", "worked in lane order"],
                      ["dtw_mm", "from the ideal (DTW)"]] as const).map(([k, words]) => {
                      const info = dataset.catalogue.find((i) => i.key === k)!, r = rankOf(table, exam.id, k);
                      return <span key={k}><b>{formatValue(exam.metrics[k], info)}</b> {words}{r && <small> ({r.rank} of {r.n})</small>}</span>;
                    })}
                  </p>
                  <p className="hint">Grey dashes: where they pressed. Blue dashes: the ideal vertical strips, outer edge to middle.</p>
                </div>
              ) : (
                <div className="path-text">
                  <p>Zone order learnt from <b>{routes?.learned.from.join(", ") || "–"}</b>, the examiners with the best mix of coverage and path efficiency.</p>
                  <p className="hint">Each breast is split into 3 x 3 zones. The numbers follow the moves those examiners made most often (a simple Markov model).</p>
                </div>
              )}
              <MapCanvas dataset={dataset} surface={surface}
                ghost={pathMode === "ideal" ? theirs : null}
                overlays={!routes ? [] : pathMode === "ideal"
                  ? [{ path: asPath(routes.ideal), colour: "#1d4f91", width: 1.6, dash: [6, 4] }]
                  : [{ path: asPath(routes.learned), colour: "#e07b39", width: 2, numbered: true }]} />
              {motifs && motifs.mix[exam.id] && (
                <div className="stroke-mix">
                  <h4 title="Each 5 s of contact grouped with similar ones over every examination (Analysis → Paths)">Motion motif mix</h4>
                  <div className="motif-mix">
                    {motifs.mix[exam.id].map((share, k) => share > 0 && (
                      <i key={k} style={{ width: `${share * 100}%`, background: MOTIF_COLOURS[k % MOTIF_COLOURS.length] }} />
                    ))}
                  </div>
                  <div className="legend left">
                    {motifs.mix[exam.id].map((share, k) => share > 0 && (
                      <span key={k}><i className="square" style={{ background: MOTIF_COLOURS[k % MOTIF_COLOURS.length] }} />motif {k + 1} {Math.round(share * 100)}%</span>
                    ))}
                  </div>
                </div>
              )}
            </div>
            <div className="card">
              <h3>How quickly the area was covered</h3>
              <ChartCanvas className="chart curve" paint={curve} />
            </div>
            <div className="card">
              <h3>Feedback</h3>
              <ul className="tips">{exam.tips.map((t) => <li key={t}>{t}</li>)}</ul>
            </div>
            {transcript.length > 0 && (
              <div className="card said">
                <h3>What the examiner said</h3>
                <p className="hint">From the video transcript. Dashed lines on the coverage chart mark these moments.</p>
                <ul className="said-list">
                  {transcript.map((e, i) => (
                    <li key={i}>
                      <span className="time">{clockText(e.time)}</span>
                      <i className="dot" style={{ background: EVENT_COLOURS[e.kind] ?? "#9aa1ab" }} />
                      <span><b>{e.label}</b>{e.where ? ` – ${e.where}` : ""}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
