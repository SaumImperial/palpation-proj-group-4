import { useEffect, useMemo, useState } from "react";
import type { Exam } from "../../lib/api";
import { clockText } from "../../lib/format";
import { guard } from "../../lib/log";
import { Clock, useClock } from "../../lib/playback";
import { state } from "../../lib/state";
import CompareGroups from "../compare/CompareGroups";
import ComparePatterns from "../compare/ComparePatterns";
import ComparePressure from "../compare/ComparePressure";
import CompareSimilarity from "../compare/CompareSimilarity";
import Check from "../common/Check";
import ExamPane, { MapMode } from "../common/ExamPane";
import ExamSelect from "../common/ExamSelect";
import Legend from "../common/Legend";
import MetricTable from "../common/MetricTable";
import PlaybackBar from "../common/PlaybackBar";
import type { TabProps } from "./types";

const FEWEST = 2, MOST = 4;
type CompareView = "playback" | "patterns" | "pressure" | "groups" | "similarity";
const VIEWS: [CompareView, string, string][] = [
  ["playback", "Side by side", "The chosen recordings playing together"],
  ["patterns", "Search patterns", "Each examination's presses in order, from above, at one scale"],
  ["pressure", "Pressure", "How hard each examination pressed"],
  ["groups", "By group", "Measures by experience level or mode"],
  ["similarity", "Similarity", "How alike the examinations are, four ways, and the motion motifs"],
];
const LETTERS = "ABCD";

/** Two to four examinations side by side with linked playback and their measures in one table; any number
 *  of them, chosen with the chips, in the Search patterns and Pressure views. */
export default function CompareTab({ active, dataset, surface, trim, request, go }: TabProps) {
  const s = dataset.settings;
  const clock = useMemo(() => new Clock(), []);
  const { position } = useClock(clock);
  const [ids, setIds] = useState<string[]>(() => dataset.exams.slice(0, FEWEST).map((e) => e.id));
  const [exams, setExams] = useState<(Exam | null)[]>([]);
  const [byPercent, setByPercent] = useState(false);
  const [mode, setMode] = useState<MapMode>("recent");
  const [showLumps, setShowLumps] = useState(false);
  const [tableOn, setTableOn] = useState(true);
  const [trail, setTrail] = useState(s.defaultTrail);
  const [view, setView] = useState<CompareView>("playback");
  // the examinations shown in the Search patterns and Pressure views: as many as you like
  const [chosen, setChosen] = useState<string[]>(() => dataset.exams.slice(0, FEWEST).map((e) => e.id));

  // "Compare selected" in All examinations: side by side takes up to four, more open as search patterns
  useEffect(() => {
    if (!request?.ids?.length) return;
    setChosen(request.ids);
    if (request.ids.length <= MOST) setIds(request.ids);
    else setView((v) => (v === "playback" ? "patterns" : v));
  }, [request]);
  // new data: keep the examinations that are still loaded, fill up to two
  useEffect(() => {
    const all = dataset.exams.map((e) => e.id);
    setIds((old) => {
      const keep = old.filter((id) => all.includes(id));
      while (keep.length < FEWEST && all.length) keep.push(all.find((id) => !keep.includes(id)) ?? all[0]);
      return keep;
    });
    setChosen((old) => {
      const keep = old.filter((id) => all.includes(id));
      return keep.length ? keep : all.slice(0, FEWEST);
    });
  }, [dataset]);

  useEffect(() => {
    if (!active || view !== "playback") return;
    let current = true;
    guard(async () => {
      const loaded = await Promise.all(ids.map((id) => state.exam(id)));
      if (current) setExams(loaded);
    });
    return () => { current = false; };
  }, [active, ids, trim, dataset, view]);

  // the clock runs over the longest examination, in seconds or in % of each examination
  const longest = Math.max(...exams.map((e) => e?.duration ?? 0), 1);
  useEffect(() => {
    if (byPercent) clock.setSpan(100, 100 / longest); else clock.setSpan(longest);
  }, [clock, byPercent, longest]);

  const timeOf = (exam: Exam | null) => {
    const d = exam?.duration ?? 0;
    return byPercent ? (position / 100) * d : Math.min(position, d);
  };
  const seekFrom = (exam: Exam | null, t: number) => {
    const d = exam?.duration ?? 0;
    clock.seek(byPercent && d ? (100 * t) / d : t);
  };
  const addSlot = () => {
    const next = dataset.exams.find((e) => !ids.includes(e.id))?.id ?? dataset.exams[0].id;
    setIds([...ids, next]);
  };

  const shown = exams.length === ids.length ? exams : ids.map(() => null);
  const columns = shown.map((e, i) => ({ key: `${i}`, head: LETTERS[i], sub: ids[i], metrics: e?.metrics ?? null }));

  const viewSwitch = (
    <div className="seg view-switch">
      {VIEWS.map(([k, label, title]) => <button key={k} className={view === k ? "on" : ""} title={title} onClick={() => setView(k)}>{label}</button>)}
    </div>
  );
  // one chip per examination, in the data's order, so the grid keeps the same order whatever was clicked
  const toggle = (id: string) => setChosen((old) => (old.includes(id)
    ? old.filter((c) => c !== id)
    : dataset.exams.map((e) => e.id).filter((e) => e === id || old.includes(e))));
  const picker = (
    <div className="exam-chips" role="group" aria-label="Examinations to compare">
      <span className="hint">Compare:</span>
      {dataset.exams.map((e) => (
        <button key={e.id} className={`chip${chosen.includes(e.id) ? " on" : ""}`} title={e.title} aria-pressed={chosen.includes(e.id)}
          onClick={() => toggle(e.id)}>{e.id}</button>
      ))}
      <button className="chip" onClick={() => setChosen(dataset.exams.map((e) => e.id))}>All</button>
      <button className="chip" onClick={() => setChosen([])}>None</button>
    </div>
  );
  const picks = view === "patterns" || view === "pressure";

  if (view !== "playback") {
    return (
      <section className="view">
        <div className="toolbar">
          {viewSwitch}
          {picks && picker}
        </div>
        {picks && chosen.length === 0 && <p className="hint">Click the examinations above to compare them, or All.</p>}
        {view === "patterns" && chosen.length > 0 && (
          <>
            <ComparePatterns dataset={dataset} ids={chosen} active={active} trim={trim} go={go} />
            <div className="legend">
              <span><i className="dot" />left finger</span><span><i className="square" />right finger</span>
              <span className="sep">press colour = hardest pressure:</span>
              {(["light", "medium", "deep"] as const).map((l) => <span key={l}><i className="dot" style={{ background: s.levelColours[l] }} />{l}</span>)}
              <span className="sep">dotted line = order of presses · ✕ = navel · click a name to open it in the 2D view</span>
            </div>
          </>
        )}
        {view === "pressure" && chosen.length > 0 && <ComparePressure dataset={dataset} ids={chosen} active={active} trim={trim} />}
        {view === "groups" && <CompareGroups dataset={dataset} active={active} trim={trim} go={go} />}
        {view === "similarity" && <CompareSimilarity dataset={dataset} active={active} trim={trim} go={go} />}
      </section>
    );
  }

  return (
    <section className="view">
      <div className="toolbar">
        {viewSwitch}
        <button disabled={ids.length >= MOST} onClick={addSlot}>+ Add recording</button>
        <select value={byPercent ? "percent" : "seconds"} onChange={(e) => setByPercent(e.target.value === "percent")}
          title="By %: every examination starts and finishes together, however long each took">
          <option value="seconds">Line up by seconds</option>
          <option value="percent">Line up by % of examination</option>
        </select>
        <select value={mode} onChange={(e) => setMode(e.target.value as MapMode)}>
          <option value="recent">Map shows: last X seconds</option>
          <option value="coverage">Map shows: coverage so far</option>
        </select>
        <Check label="Show lumps" checked={showLumps} onChange={setShowLumps} disabled={!dataset.hasLumps}
          title={dataset.hasLumps ? "" : "The study data does not say where the lumps are yet."} />
        <Check label="Measures table" checked={tableOn} onChange={setTableOn} />
      </div>
      <div className="body">
        <div className="compare-cols" data-count={ids.length}>
          {ids.map((id, i) => (
            <div key={i} className="compare-col card">
              <div className="col-head">
                <b className="tag">{LETTERS[i]}</b>
                <ExamSelect dataset={dataset} value={id} label={null}
                  onChange={(v) => setIds(ids.map((old, j) => (j === i ? v : old)))} />
                <button className="icon" title="Remove this recording" disabled={ids.length <= FEWEST}
                  onClick={() => setIds(ids.filter((_, j) => j !== i))}>×</button>
              </div>
              <ExamPane modes={[mode]} legend={false} dataset={dataset} surface={surface} exam={shown[i]}
                time={timeOf(shown[i])} trail={trail} showMissed coverageFollows padFrames={null} ghost={null}
                showLumps={showLumps} onSeek={(t) => seekFrom(shown[i], t)} />
            </div>
          ))}
        </div>
        {tableOn && (
          <div className="compare-table card">
            <MetricTable compact catalogue={dataset.catalogue} columns={columns}
              difference={ids.length === 2 ? { from: 0, to: 1, title: "B − A" } : undefined} />
          </div>
        )}
      </div>
      <Legend dataset={dataset} />
      <PlaybackBar clock={clock} settings={s} active={active} trail={trail} onTrail={setTrail}
        format={byPercent ? (p) => `${p.toFixed(0)}% of examination` : (p, span) => `${clockText(p)} / ${clockText(span)}`} />
    </section>
  );
}
