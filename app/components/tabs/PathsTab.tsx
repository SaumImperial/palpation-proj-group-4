/* eslint-disable @next/next/no-img-element -- the pictures are small data: URIs made by the backend, not files to optimise */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, PathImages, PatternPart, Patterns, Similarity, View } from "../../lib/api";
import { clockText } from "../../lib/format";
import { guard } from "../../lib/log";
import { MOTIF_COLOURS, paintRose, paintTimeline, regionColour, regionName } from "../../lib/draw/paths";
import ChartCanvas from "../common/ChartCanvas";
import ExamSelect, { keepOrFirst } from "../common/ExamSelect";
import type { TabProps } from "./types";

const PATTERN_WORDS: Record<string, string> = {
  strip: "Strip (rows up and down)", circular: "Circular (round the breast)", radial: "Radial (spokes from the centre)",
  mixed: "Mixed (no single pattern)", "too short": "Too little contact to tell",
};
const VIEW_WORDS: Record<View, string> = { top: "From above", front: "From the feet", side: "From the side" };
const pct = (v: number | undefined) => (v == null ? "–" : `${Math.round(v * 100)}%`);

/** The search pattern of one examination (api/analysis/patterns.py) and how it compares with the others (api/ml.py). */
export default function PathsTab({ active, dataset, trim, request, go }: TabProps) {
  const [examId, setExamId] = useState(() => keepOrFirst(dataset, ""));
  const [patterns, setPatterns] = useState<Patterns | null>(null);
  const [images, setImages] = useState<PathImages | null>(null);
  const [similarity, setSimilarity] = useState<Similarity | null>(null);
  const [part, setPart] = useState("overall");

  useEffect(() => { if (request?.id) setExamId(request.id); }, [request]);
  useEffect(() => { setExamId((id) => keepOrFirst(dataset, id)); setSimilarity(null); }, [dataset, trim]);
  useEffect(() => { setPart("overall"); }, [examId]);

  useEffect(() => {
    if (!active || !examId) return;
    let current = true;
    guard(async () => {
      const [p, im] = await Promise.all([api.patterns(examId, trim), api.pathImages(examId, trim)]);
      if (current) { setPatterns(p); setImages(im); }
    });
    return () => { current = false; };
  }, [active, examId, trim, dataset]);

  // over every examination: slower, so loaded once per dataset, after this examination's own results
  useEffect(() => {
    if (!active || similarity || !patterns) return;
    let current = true;
    guard(async () => { const s = await api.similarity(trim); if (current) setSimilarity(s); });
    return () => { current = false; };
  }, [active, similarity, patterns, trim]);

  const parts = useMemo(() => {
    if (!patterns?.overall || !("tStart" in patterns.overall)) return [];
    const out: { key: string; label: string; stats: PatternPart }[] = [
      { key: "overall", label: "Whole examination", stats: patterns.overall as PatternPart }];
    for (const [k, v] of Object.entries(patterns.perBreast)) {
      out.push({ key: `breast:${k}`, label: dataset.breasts.find((b) => b.key === k)?.label ?? k, stats: v });
    }
    patterns.phases.forEach((p) => out.push({ key: `phase:${p.name}`, label: `${p.name} third`, stats: p }));
    patterns.episodes.forEach((e) => out.push({ key: `episode:${e.index}`, label: `Episode ${e.index}`, stats: e }));
    return out;
  }, [patterns, dataset]);
  const shown = parts.find((p) => p.key === part) ?? parts[0];
  const stats = shown?.stats;

  const duration = patterns && stats ? Math.max(parts[0].stats.tEnd, ...patterns.visits.map((v) => v.tEnd)) : 0;
  const motifs = similarity?.motifs.timelines[examId] ?? null;
  const timeline = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) =>
    patterns ? paintTimeline(ctx, w, h, { duration, episodes: patterns.episodes, phases: patterns.phases,
      visits: patterns.visits, motifs, selected: part, breasts: dataset.breasts }) : [],
  [patterns, duration, motifs, part, dataset]);
  const sides: [string, string] = useMemo(() => {
    const neg = dataset.breasts.find((b) => b.cz < 0)?.label, pos = dataset.breasts.find((b) => b.cz >= 0)?.label;
    return [neg ? `${neg.split(" ")[0]} side` : "−z", pos ? `${pos.split(" ")[0]} side` : "+z"];
  }, [dataset]);
  const rose = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) =>
    stats ? paintRose(ctx, w, h, stats.heading.binEdges, stats.heading.rose,
      stats.heading.axialResultantLength > 0.15 ? stats.heading.meanAxis : null, sides) : [],
  [stats, sides]);

  const pickTimeline = (id: string) => { if (id.startsWith("episode:") || id.startsWith("phase:")) setPart(id === part ? "overall" : id); };
  const name = (r: string) => regionName(r, dataset.breasts);
  const short = (r: string) => patterns?.regionNames[r] ?? r;

  return (
    <section className="view">
      <div className="toolbar">
        <ExamSelect dataset={dataset} value={examId} onChange={setExamId} />
        {parts.length > 0 && (
          <label>Part:{" "}
            <select value={shown.key} onChange={(e) => setPart(e.target.value)}>
              {parts.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
            </select>
          </label>
        )}
        <span className="grow" />
        {patterns?.source === "motion" && <span className="badge warn" title={patterns.notes[0]}>From movement, not presses</span>}
        <button onClick={() => go("review", { id: examId })}>Open in the 2D view</button>
      </div>

      {patterns && !stats && <p className="hint">This recording has no contact to analyse.</p>}
      {patterns && stats && (
        <>
          <div className="card">
            <div className="card-head">
              <h3>Examination timeline</h3>
              <span className="hint">Episodes are split by lifts of the hand. Click an episode or a third to look at just that part.</span>
            </div>
            <ChartCanvas className={`chart timeline${motifs ? " four" : ""}`} paint={timeline} onPick={pickTimeline} />
            <div className="legend inline">
              {["centre", "upper_outer", "upper_inner", "lower_outer", "lower_inner", "under", "periphery"]
                .filter((k) => k !== "under" || patterns.visits.some((v) => v.region.endsWith(":under"))).map((k) => (
                <span key={k}><i className="dot" style={{ background: regionColour(k === "periphery" ? k : `x:${k}`) }} />
                  {k === "periphery" ? "periphery" : k === "under" ? "under the breast (estimate)" : k.replace("_", " ")}</span>
              ))}
            </div>
          </div>

          <div className="paths-grid">
            <div className="card">
              <div className="card-head"><h3>Search pattern</h3><span className="hint">{shown.label}</span></div>
              <div className="pattern-label">{PATTERN_WORDS[stats.pattern.label] ?? stats.pattern.label}</div>
              {(["strip", "circular", "radial"] as const).map((k) => (
                <div key={k} className="meter" title="Score from 0 to 1; the label needs the top score above its threshold (see Estimated values)">
                  <span>{k}</span><div><i style={{ width: `${Math.min(stats.pattern[k], 1) * 100}%` }} /></div>
                  <b>{stats.pattern[k].toFixed(2)}</b>
                </div>
              ))}
              <dl className="facts">
                <dt>Time</dt><dd>{clockText(stats.tStart)}–{clockText(stats.tEnd)} ({Math.round(stats.activeTime)} s touching)</dd>
                <dt>Presses</dt><dd>{stats.nPresses}</dd>
                <dt>Path</dt><dd>{(stats.pathLength / 1000).toFixed(2)} m at {stats.speed.toFixed(0)} mm/s</dd>
                <dt>Turning</dt><dd>{stats.heading.rotationSense ?? "–"} ({pct(stats.heading.rotationConsistency)} consistent)</dd>
                <dt>Round / in-out</dt><dd>{pct(stats.heading.tangentialShare)} / {pct(stats.heading.radialShare)} of the motion</dd>
                <dt>Small circling</dt><dd>{stats.heading.tortuosity.toFixed(1)}× the smoothed path</dd>
              </dl>
            </div>

            <div className="card">
              <div className="card-head"><h3>Direction of travel</h3><span className="hint">share of path per direction, as seen from above</span></div>
              <ChartCanvas className="chart rose" paint={rose} />
              <p className="hint">
                Dashed line: the main axis ({pct(stats.heading.axialResultantLength)} aligned,{" "}
                {stats.heading.reversals} reversals along it). Up and down the body: {pct(stats.heading.headFeetShare)};
                across: {pct(stats.heading.acrossShare)}.
              </p>
            </div>

            <div className="card">
              <div className="card-head">
                <h3>Sequence by area</h3>
                <span className="hint">{stats.sequence.nVisits} visits, {stats.sequence.revisits} revisits, {stats.sequence.nRegions} areas</span>
              </div>
              <div className="visit-chips">
                {stats.sequence.string.split(" > ").slice(0, 80).map((s, i) => <span key={i} className="visit">{s}</span>)}
                {stats.sequence.nVisits > 80 && <span className="hint">+{stats.sequence.nVisits - 80} more</span>}
              </div>
              <h4>Time per area</h4>
              {Object.entries(stats.sequence.dwell).sort((a, b) => b[1] - a[1]).map(([r, s]) => (
                <div key={r} className="meter" title={name(r)}>
                  <span>{short(r)}</span>
                  <div><i style={{ width: `${(s / Math.max(stats.activeTime, 1e-9)) * 100}%`, background: regionColour(r) }} /></div>
                  <b>{s.toFixed(0)} s</b>
                </div>
              ))}
              <p className="hint">R / L = right / left breast; UO, UI, LO, LI = upper / lower, outer / inner quadrant; C = centre; U = under the breast (estimate); P = periphery.</p>
            </div>

            <div className="card">
              <div className="card-head">
                <h3>Moves between areas</h3>
                <span className="hint">whole examination, {patterns.transitions.nTransitions} moves</span>
              </div>
              <Transitions patterns={patterns} name={name} short={short} />
            </div>

            <div className="card">
              <div className="card-head"><h3>The path as pictures</h3><span className="hint">whole examination, brighter = longer</span></div>
              <div className="path-images">
                {images && (Object.keys(VIEW_WORDS) as View[]).map((v) => (
                  <figure key={v}><img alt={VIEW_WORDS[v]} src={`data:image/png;base64,${images.views[v]}`} /><figcaption>{VIEW_WORDS[v]}</figcaption></figure>
                ))}
              </div>
              <p className="hint">Every examination is drawn at the same scale. These pictures are what the similarity below compares.</p>
            </div>

            <div className="card">
              <div className="card-head"><h3>Most similar examinations</h3></div>
              {!similarity ? <p className="hint">Comparing every examination…</p> : (
                <SimilarExams similarity={similarity} examId={examId} open={setExamId} />
              )}
            </div>
          </div>

          <details className="card methods">
            <summary>Methods, notes and references</summary>
            <ul>{patterns.notes.map((n) => <li key={n}>{n}</li>)}</ul>
            <p className="hint">The full method and the thresholds are in docs/analysis.md.</p>
            <ul className="refs">
              {Object.values({ ...patterns.references, ...(similarity?.references ?? {}) }).map((r) => <li key={r}>{r}</li>)}
            </ul>
          </details>
        </>
      )}
    </section>
  );
}

/** The Markov transition table: how often a visit to one area is followed by each other area. */
function Transitions({ patterns, name, short }: { patterns: Patterns; name: (r: string) => string; short: (r: string) => string }) {
  const tm = patterns.transitions;
  const used = tm.regions.map((_, i) => i).filter((i) => tm.counts[i].some((c) => c > 0) || tm.counts.some((row) => row[i] > 0));
  if (!used.length) return <p className="hint">No moves between areas.</p>;
  return (
    <>
      <div className="scroll transitions">
        <table>
          <thead><tr><th>from \ to</th>{used.map((j) => <th key={j} title={name(tm.regions[j])}>{short(tm.regions[j])}</th>)}</tr></thead>
          <tbody>
            {used.map((i) => (
              <tr key={i}>
                <th title={name(tm.regions[i])}>{short(tm.regions[i])}</th>
                {used.map((j) => {
                  const p = tm.probabilities[i][j];
                  return (
                    <td key={j} style={{ background: p ? `rgba(47, 111, 181, ${0.12 + 0.88 * p})` : undefined, color: p > 0.55 ? "#fff" : undefined }}
                      title={`${name(tm.regions[i])} → ${name(tm.regions[j])}: ${tm.counts[i][j]} moves`}>
                      {p ? Math.round(p * 100) : ""}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="hint">
        Each row: where the finger went next, as % of moves. Transition entropy {tm.transitionEntropyNorm.toFixed(2)} (0 = always
        the same next area, 1 = any area equally likely); spread over areas {tm.stationaryEntropyNorm.toFixed(2)}.
      </p>
    </>
  );
}

/** The three nearest examinations by each of the four similarity measures, and this examination's motion motifs. */
function SimilarExams({ similarity, examId, open }: { similarity: Similarity; examId: string; open: (id: string) => void }) {
  const m = similarity.motifs;
  const mix = m.mix[examId];
  return (
    <>
      <table className="nearest">
        <tbody>
          {Object.entries(similarity.methods).map(([key, method]) => (
            <tr key={key}>
              <th title={method.description}>{similarity.methodNames[key] ?? key}</th>
              <td>
                {(method.nearest[examId] ?? []).map((n) => (
                  <button key={n.id} className="chip" onClick={() => open(n.id)} title={`distance ${n.distance}`}>{n.id}</button>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {mix && (
        <>
          <h4>Motion motifs in this examination</h4>
          <div className="motif-mix">
            {mix.map((share, k) => share > 0 && (
              <i key={k} style={{ width: `${share * 100}%`, background: MOTIF_COLOURS[k % MOTIF_COLOURS.length] }} title={`Motif ${k + 1}: ${pct(share)} of the windows`} />
            ))}
          </div>
          <div className="motif-examples">
            {m.examples.map((ex, k) => (
              <figure key={k} title={`Typical motif ${k + 1}: ${ex.id}, ${clockText(ex.tStart)}–${clockText(ex.tEnd)}`}>
                <img alt={`Motif ${k + 1}`} src={`data:image/png;base64,${ex.views.top}`} style={{ borderColor: MOTIF_COLOURS[k % MOTIF_COLOURS.length] }} />
                <figcaption>{k + 1}</figcaption>
              </figure>
            ))}
          </div>
          <p className="hint">
            Each {m.windowSeconds} s of contact is drawn as a small picture, and similar pictures are grouped ({m.nWindows} windows
            over every examination, {m.k} motifs; {m.embedding.method.toUpperCase()} + k-means). The motif lane in the timeline shows when each appears.
          </p>
        </>
      )}
    </>
  );
}
