import { useEffect, useMemo, useRef, useState } from "react";
import { api, Exam, TimeEvent } from "../../lib/api";
import { clockText } from "../../lib/format";
import { guard } from "../../lib/log";
import { Clock, useClock } from "../../lib/playback";
import { state } from "../../lib/state";
import { forceLevel, HANDS } from "../../lib/timeline";
import Check from "../common/Check";
import ExamPane, { ghostPath, paneReadout } from "../common/ExamPane";
import Est, { estimatesByKey } from "../common/Estimate";
import ExamSelect, { keepOrFirst } from "../common/ExamSelect";
import PlaybackBar from "../common/PlaybackBar";
import VideoPanel from "../common/VideoPanel";
import type { TabProps } from "./types";

/** One examination: live and coverage maps, pressure plot, playback, "right now", jump-to, reference path, notes. */
export default function ReviewTab({ active, dataset, surface, trim, request }: TabProps) {
  const s = dataset.settings;
  const clock = useMemo(() => new Clock(), []);
  const { position: time } = useClock(clock);
  const [examId, setExamId] = useState(() => keepOrFirst(dataset, ""));
  const [exam, setExam] = useState<Exam | null>(null);
  const [trail, setTrail] = useState(s.defaultTrail);
  const [showLumps, setShowLumps] = useState(false);
  const [showMissed, setShowMissed] = useState(true);
  const [coverageFollows, setCoverageFollows] = useState(false);
  const [padOn, setPadOn] = useState(false);
  const [padFrames, setPadFrames] = useState<Uint8Array | null>(null);
  const [ghostId, setGhostId] = useState("");
  const [ghost, setGhost] = useState<Exam | null>(null);
  const [events, setEvents] = useState<TimeEvent[]>([]);

  // another tab asked to show an examination here
  useEffect(() => { if (request?.id) setExamId(request.id); }, [request]);
  // new data: keep the same examination if it is still there
  useEffect(() => { setExamId((id) => keepOrFirst(dataset, id)); }, [dataset]);

  // load the examination (cached), but only while this tab is on screen
  useEffect(() => {
    if (!active || !examId) return;
    let current = true;
    guard(async () => {
      const e = await state.exam(examId);
      if (!current) return;
      if (e !== exam) { setExam(e); clock.setSpan(e.duration); }
      const [ev] = await Promise.all([api.events(e.id, trim)]);
      if (current) setEvents(ev);
    });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, examId, trim, dataset]);

  useEffect(() => {
    let current = true;
    setPadFrames(null);
    if (active && padOn && exam?.hasPad) guard(async () => { const f = await state.padFrames(exam.id); if (current) setPadFrames(f); });
    return () => { current = false; };
  }, [active, padOn, exam]);

  useEffect(() => {
    let current = true;
    if (!ghostId) setGhost(null);
    else if (active) guard(async () => { const g = await state.exam(ghostId); if (current) setGhost(g); });
    return () => { current = false; };
  }, [active, ghostId, trim, dataset]);

  const ghostLine = useMemo(() => ghostPath(ghost, s.contactForce), [ghost, s.contactForce]);
  const seniors = dataset.exams.filter((e) => e.level === "senior");
  const readout = exam ? paneReadout(exam, dataset, time) : null;

  return (
    <section className="view">
      <div className="toolbar">
        <ExamSelect dataset={dataset} value={examId} onChange={setExamId} />
        <Check label="Show lumps" checked={showLumps} onChange={setShowLumps} disabled={!dataset.hasLumps}
          title={dataset.hasLumps ? "" : "The study data does not say where the lumps are yet."} />
        <Check label="Highlight missed areas" checked={showMissed} onChange={setShowMissed} />
        <Check label="Build coverage up during playback" checked={coverageFollows} onChange={setCoverageFollows} />
        <Check label="Pressure pad" checked={padOn} onChange={setPadOn} disabled={!exam?.hasPad}
          title={exam?.hasPad ? "Show what the pressure pad under the model feels, in place of the finger heat"
            : "This examination has no pressure-pad data in this version."} />
        <select value="" title="Move playback to a teaching moment"
          onChange={(e) => { if (e.target.value !== "") clock.seek(Math.max(Number(e.target.value) - 1, 0)); }}>
          <option value="">Jump to…</option>
          {events.map((ev, i) => (
            <option key={i} value={ev.time == null ? "" : String(ev.time)} disabled={ev.time == null}>
              {ev.label} ({ev.time == null ? "never" : clockText(ev.time)})
            </option>
          ))}
        </select>
        <label title="Draw a senior clinician's path as a faint dashed line for comparison">
          Reference path:{" "}
          <select value={ghostId} onChange={(e) => setGhostId(e.target.value)}>
            <option value="">None</option>
            {seniors.map((e) => <option key={e.id} value={e.id}>{e.id}</option>)}
          </select>
        </label>
      </div>
      <div className="body">
        <ExamPane modes={["recent", "coverage"]} dataset={dataset} surface={surface} exam={exam} time={time} trail={trail}
          showMissed={showMissed} coverageFollows={coverageFollows} padFrames={padFrames} ghost={ghostLine}
          showLumps={showLumps} onSeek={(t) => clock.seek(t)} />
        <aside>
          <VideoPanel exam={exam} clock={clock} dataset={dataset} />
          <h4>Right now<Est estimates={estimatesByKey(dataset, ["pressure_bands", "contact_force", "breasts", "finger_radius"])} /></h4>
          <div className="now">
            {readout && HANDS.map((h) => {
              const level = forceLevel(readout.forces[h], s);
              return (
                <p key={h}>
                  <b>{s.handNames[String(h)]}</b><br />
                  <i className="dot big" style={{ background: s.levelColours[level] }} />
                  {level === "none" ? " not touching" : ` ${level} pressure`} ({Math.max(0, readout.forces[h]).toFixed(2)})
                </p>
              );
            })}
            {readout && (
              <>
                <p><b>Examining</b><br />{readout.phase || "between breasts / not examining"}</p>
                <p><b>Area palpated so far</b><br /><span className="big-number">{readout.coveragePct.toFixed(0)}%</span></p>
              </>
            )}
          </div>
          <TrainerNotes examId={exam?.id ?? ""} />
        </aside>
      </div>
      <PlaybackBar clock={clock} settings={s} active={active} trail={trail} onTrail={setTrail} />
    </section>
  );
}

/** Notes for one examination, saved a moment after typing stops (and printed on the PDF report). */
function TrainerNotes({ examId }: { examId: string }) {
  const [text, setText] = useState("");
  const [saved, setSaved] = useState("");
  const timer = useRef(0);
  const pending = useRef<{ id: string; text: string } | null>(null);

  const save = () => {
    window.clearTimeout(timer.current);
    const p = pending.current;
    pending.current = null;
    if (p) guard(async () => { await api.saveNote(p.id, p.text); setSaved("Saved"); });
  };

  useEffect(() => {
    if (!examId) return;
    let current = true;
    setText(""); setSaved("");
    guard(async () => { const n = await api.note(examId); if (current) setText(n.text); });
    return () => { current = false; save(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [examId]);

  return (
    <>
      <h4>Trainer notes <span className="hint">{saved}</span></h4>
      <textarea value={text} placeholder="Trainer notes for this examination. Saved automatically and printed on the report."
        onChange={(e) => {
          setText(e.target.value); setSaved("");
          pending.current = { id: examId, text: e.target.value };
          window.clearTimeout(timer.current);
          timer.current = window.setTimeout(save, 700);
        }}
        onBlur={save} />
    </>
  );
}
