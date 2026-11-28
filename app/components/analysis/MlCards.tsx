// The machine-learning cards on the Analysis tab: stroke types, the expert vs novice classifier and the
// checks against the video transcripts. Each fetches its own result (worked out once on the backend).

import { useEffect, useState } from "react";
import { api, Dataset, SkillCheck, Strokes, TranscriptCheck } from "../../lib/api";
import { guard } from "../../lib/log";
import { MixBar, StrokeTile, ZoneMap } from "../common/Strokes";

function useResult<T>(active: boolean, load: () => Promise<T>, deps: unknown[]): [T | null, boolean] {
  const [value, setValue] = useState<T | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!active) return;
    let current = true;
    setFailed(false);
    guard(async () => {
      try { const v = await load(); if (current) setValue(v); } catch (err) { if (current) setFailed(true); throw err; }
    });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, ...deps]);
  return [value, failed];
}

const pct = (v: number) => `${Math.round(100 * v)}%`;

export function StrokeCard({ active, dataset, trim, highlight, onPick }: {
  active: boolean; dataset: Dataset; trim: boolean; highlight: string | null; onPick: (id: string) => void;
}) {
  const [s, failed] = useResult<Strokes>(active, () => api.strokes(trim), [trim, dataset]);
  let body;
  if (failed) body = <p className="hint">Stroke types could not be worked out for this data.</p>;
  else if (!s) body = <p className="hint">Working out stroke types…</p>;
  else if (!s.types.length) body = <p className="hint">Too few pieces of movement ({s.pieces}) to group.</p>;
  else {
    const main = s.methods[0];
    body = (
      <>
        <p className="hint">
          Every examination is cut into {s.pieces} pieces of about {s.seconds_per_piece?.toFixed(1)} s of continuous touching.
          Each piece is described by its shape (travel, size, straightness, turning, force, up-and-down vs across) and similar
          pieces are grouped with k-means. No labels are used. Bold line: the most typical piece; faint lines: other typical
          ones; dot: where it starts. Boxes are 80 mm across, head at the top, outer side to the right.
        </p>
        <div className="stroke-tiles">{s.types.map((t) => <StrokeTile key={t.id} t={t} />)}</div>
        <div className="stroke-grid">
          <div>
            <h4>Each examiner&apos;s mix</h4>
            <div className="mix-list">
              {Object.keys(s.mix).sort().map((id) => (
                <div key={id} className={`mix-row${id === highlight ? " on" : ""}`} onClick={() => onPick(id)}>
                  <span>{id}</span><MixBar mix={s.mix[id]} types={s.types} />
                </div>
              ))}
            </div>
            <p className="hint">Click an examiner to highlight them everywhere on this page.</p>
          </div>
          <div>
            <h4>Where examiners agree</h4>
            <ZoneMap dataset={dataset} strokes={s} />
            <p className="hint">
              Each breast in 3 x 3 zones, coloured by the stroke type examiners used most there. The number is how much of
              the time they used it (averaged over examiners): strong colour = they agree, faint = they differ.
            </p>
          </div>
          <div>
            <h4>Ways of describing a piece, compared</h4>
            <table className="metrics">
              <thead>
                <tr><th>Features</th><th className="num">Groups</th>
                  <th className="num" title="Silhouette: -1 to 1, higher = groups more clearly apart">Separation</th>
                  <th className="num" title="Adjusted Rand index on random 80% subsets: 1 = the same groups every time">Stability</th></tr>
              </thead>
              <tbody>
                {s.methods.map((m) => (
                  <tr key={m.method}><td>{m.method}{m === main ? " (shown)" : ""}</td><td className="num">{m.k}</td>
                    <td className="num">{m.silhouette.toFixed(2)}</td><td className="num">{m.stability.toFixed(2)}</td></tr>
                ))}
              </tbody>
            </table>
            <p className="hint">
              Grid + POD describes where a piece goes on an 8 x 8 grid around it (first and second half), reduced to
              {` ${s.pod_modes}`} main patterns, as in grid-based gesture clustering. Shape measures are shown because their
              groups can be named. Separation is low for all three: movements blend into each other rather than forming sharp
              types, but the groups found are stable.
            </p>
          </div>
        </div>
      </>
    );
  }
  return <div className="card wide"><div className="card-head"><h3>Stroke types</h3></div>{body}</div>;
}

export function SkillCard({ active, dataset, trim }: { active: boolean; dataset: Dataset; trim: boolean }) {
  const [sk, failed] = useResult<SkillCheck>(active, () => api.skill(trim), [trim, dataset]);
  let body;
  if (failed) body = <p className="hint">The classifier could not be run on this data.</p>;
  else if (!sk) body = <p className="hint">Checking for experience levels…</p>;
  else {
    const features = (
      <p className="hint">{sk.features.length} features: {sk.features.map((f) => f.name).join(", ")}. Stroke mix = share of each stroke type in that examination.</p>
    );
    const method = (
      <p className="hint">
        Method: logistic regression on standardised features, tested by leaving one examiner out at a time, compared with
        simple guesses, plus a permutation test (the same pipeline on shuffled labels). A random forest was tried and left out:
        with this few examinations its score swung widely and shuffled labels scored nearly as well.
      </p>
    );
    if (!sk.ready) {
      body = (
        <>
          <p><b>Ready, waiting for experience levels. </b>{sk.reason}</p>
          <p>To run it, add <code>participants.csv</code> to the <code>data/</code> folder with columns{" "}
            <code>participant_id,experience_level</code> (for example <code>ID002,senior</code>), using junior or senior, then reload the data.</p>
          {features}{method}
        </>
      );
    } else {
      const sig = (sk.permutation_p ?? 1) < 0.05;
      body = (
        <div className="check-grid">
          <div>
            <p>{sk.examinations} labelled examinations ({sk.counts.junior} junior, {sk.counts.senior} senior), each predicted by a model that never saw that examiner.</p>
            <table className="metrics">
              <thead><tr><th>Model</th><th className="num">Balanced accuracy</th><th className="num">AUC</th><th className="num">Correct</th></tr></thead>
              <tbody>
                {Object.entries(sk.compared ?? {}).map(([name, sc]) => (
                  <tr key={name}><td>{name}</td><td className="num">{pct(sc.balanced_accuracy)}</td>
                    <td className="num">{sc.auc == null ? "–" : sc.auc.toFixed(2)}</td><td className="num">{sc.correct} of {sc.tested}</td></tr>
                ))}
              </tbody>
            </table>
            <p>Permutation test: shuffled labels averaged {pct(sk.shuffled_mean ?? 0.5)} over {sk.shuffles} shuffles; p = {sk.permutation_p?.toFixed(3)}.{" "}
              <b>{sig ? "The difference is unlikely to be luck." : "Not distinguishable from luck with this many examinations."}</b></p>
          </div>
          <div>
            <h4>What separates the groups (logistic regression weights)</h4>
            <table className="metrics"><tbody>
              {(sk.weights ?? []).slice(0, 8).map((w) => (
                <tr key={w.name}><td>{w.name}</td><td className="num">{w.weight.toFixed(2)}</td><td>{w.direction}</td></tr>
              ))}
            </tbody></table>
            {features}{method}
          </div>
        </div>
      );
    }
  }
  return <div className="card wide"><div className="card-head"><h3>Expert vs novice classifier</h3></div>{body}</div>;
}

export function TranscriptCard({ active, dataset }: { active: boolean; dataset: Dataset }) {
  const [c, failed] = useResult<TranscriptCheck>(active, () => api.transcriptCheck(), [dataset]);
  let body;
  if (failed) body = <p className="hint">The transcript check could not be run on this data.</p>;
  else if (!c) body = <p className="hint">Checking against the transcripts…</p>;
  else if (!c.sessions) body = <p className="hint">No transcript events (data/events.csv) for the loaded examinations.</p>;
  else {
    const significant = c.signals.filter((s) => s.p_value < 0.05);
    body = (
      <div className="check-grid">
        <div>
          <h4>Side switches</h4>
          <p>The app splits each examination into right and left breast phases from the finger positions. Against the{" "}
            <b>{c.side_switches} switches</b> the examiners announced in {c.sessions} transcribed sessions, the split was a median of{" "}
            <b>{c.side_switch_median_error_s?.toFixed(1) ?? "–"} s</b> away, and{" "}
            {c.side_switch_within_10s == null ? "–" : pct(c.side_switch_within_10s)} were within 10 s.</p>
          <p className="hint">So the phase timeline in the app matches what the examiners said they were doing.</p>
        </div>
        <div>
          <h4>Lump reports</h4>
          <p>For each of the <b>{c.lump_reports} times</b> an examiner said they felt a lump ({c.window}), each signal is ranked
            within that examination (0.5 = typical) and compared with {c.shuffles} sets of random moments.</p>
          <table className="metrics">
            <thead><tr><th>Fingers…</th><th className="num">At lump reports</th><th className="num">At random moments</th><th className="num">p</th></tr></thead>
            <tbody>
              {c.signals.map((s) => (
                <tr key={s.signal}><td>{s.signal}</td><td className="num">{s.at_lump_reports.toFixed(2)}</td>
                  <td className="num">{s.at_random_moments.toFixed(2)}</td><td className="num">{s.p_value.toFixed(2)}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="hint">{significant.length
            ? `Differs from random (p < 0.05): ${significant.map((s) => s.signal).join(", ")}. With so few reports, treat this as a lead, not proof.`
            : "No signal differs from random (all p above 0.05). Index-finger motion and force alone cannot tell when a lump was found here: examiners also used other fingers, and transcript timing is approximate."}</p>
        </div>
      </div>
    );
  }
  return <div className="card wide"><div className="card-head"><h3>Checks against the video transcripts</h3></div>{body}</div>;
}
