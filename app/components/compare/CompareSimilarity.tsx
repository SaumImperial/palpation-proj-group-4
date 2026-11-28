/* eslint-disable @next/next/no-img-element -- the pictures are small data: URIs made by the backend, not files to optimise */
import { useCallback, useEffect, useState } from "react";
import { api, Dataset, Similarity } from "../../lib/api";
import { GROUP_COLOURS, paintScatter, paintShares } from "../../lib/draw/charts";
import { MOTIF_COLOURS } from "../../lib/draw/paths";
import { clockText } from "../../lib/format";
import { guard } from "../../lib/log";
import ChartCanvas from "../common/ChartCanvas";
import type { TabProps } from "../tabs/types";

/** How alike the examinations are (api/ml/similarity.py): a map and groups for one of four measures, and the motion motifs. */
export default function CompareSimilarity({ dataset, active, trim, go }: {
  dataset: Dataset; active: boolean; trim: boolean; go: TabProps["go"];
}) {
  const [data, setData] = useState<Similarity | null>(null);
  const [method, setMethod] = useState("motif");
  const [highlight, setHighlight] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    let current = true;
    guard(async () => { const s = await api.similarity(trim); if (current) setData(s); });
    return () => { current = false; };
  }, [active, trim, dataset]);

  const m = data?.methods[method];
  const pick = (id: string) => setHighlight((h) => (h === id ? null : id));
  const colour = (id: string) => GROUP_COLOURS[(m?.clusters[id] ?? 0) % GROUP_COLOURS.length];
  const map = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => {
    if (!data || !m) return [];
    const dots = data.ids.map((id) => ({ id, label: id, x: m.map[id][0], y: m.map[id][1], colour: colour(id) }));
    return paintScatter(ctx, w, h, dots, "← map: closer = more alike →", "", highlight, [1, 1]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, method, highlight]);
  const mixes = useCallback((ctx: CanvasRenderingContext2D, w: number, h: number) => {
    if (!data?.motifs.k || data.motifs.k < 2) return [];
    const rows = data.ids.filter((id) => data.motifs.mix[id]).map((id) => ({ id, shares: data.motifs.mix[id] }));
    const k = data.motifs.k;
    return paintShares(ctx, w, h, rows, MOTIF_COLOURS.slice(0, k), Array.from({ length: k }, (_, i) => `motif ${i + 1}`));
  }, [data]);

  if (!data) return <p className="hint">Comparing every examination (a second or two the first time)…</p>;
  const ids = data.ids;
  const order = m ? [...ids].sort((a, b) => m.clusters[a] - m.clusters[b] || a.localeCompare(b)) : ids;
  const most = m ? Math.max(...m.distances.flat(), 1e-9) : 1;
  const at = (a: string, b: string) => m!.distances[ids.indexOf(a)][ids.indexOf(b)];

  return (
    <div className="similarity-view">
      <div className="toolbar">
        <label>Alike by{" "}
          <span className="seg">
            {Object.entries(data.methodNames).map(([k, label]) => (
              <button key={k} className={method === k ? "on" : ""} title={data.methods[k]?.description} onClick={() => setMethod(k)}>{label}</button>
            ))}
          </span>
        </label>
        <span className="grow" />
        <button className="primary" disabled={!highlight} onClick={() => highlight && go("paths", { id: highlight })}>Open {highlight ?? "it"} in Paths</button>
      </div>
      {!m ? <p className="hint">{data.notes.join(" ")}</p> : (
        <div className="similarity-grid">
          <div className="card">
            <div className="card-head">
              <h3>Map of the examinations</h3>
              <span className="hint">{m.clustering.k} groups{m.clustering.silhouette != null && `, silhouette ${m.clustering.silhouette.toFixed(2)}`}</span>
            </div>
            <ChartCanvas className="chart fill" paint={map} onPick={pick} />
            <p className="hint">Measure: {m.description}. Colours are groups found by clustering. The map&apos;s axes have no units: only the distances between dots mean something.</p>
          </div>
          <div className="card">
            <div className="card-head"><h3>Distances</h3><span className="hint">darker = more alike, sorted by group</span></div>
            <div className="scroll distances">
              <table>
                <thead><tr><th />{order.map((b) => <th key={b} className={b === highlight ? "on" : ""}><i className="dot" style={{ background: colour(b) }} />{b}</th>)}</tr></thead>
                <tbody>
                  {order.map((a) => (
                    <tr key={a} className={a === highlight ? "on" : ""}>
                      <th onClick={() => pick(a)}><i className="dot" style={{ background: colour(a) }} />{a}</th>
                      {order.map((b) => {
                        const d = at(a, b), near = a === b ? 0 : 1 - d / most;
                        return <td key={b} title={`${a} – ${b}: ${d.toFixed(3)}`}
                          style={{ background: a === b ? "#f3f5f8" : `rgba(47, 111, 181, ${0.08 + 0.9 * near ** 2})`, color: near > 0.7 ? "#fff" : undefined }}>
                          {a === b ? "" : d.toFixed(2)}</td>;
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="card">
            <div className="card-head">
              <h3>Motion motifs</h3>
              <span className="hint">{data.motifs.nWindows} windows of {data.motifs.windowSeconds} s, {data.motifs.k} motifs</span>
            </div>
            <div className="motif-examples">
              {data.motifs.examples.map((ex, k) => (
                <figure key={k} title={`Typical motif ${k + 1}: ${ex.id} ${clockText(ex.tStart)}–${clockText(ex.tEnd)}, ${data.motifs.sizes[k]} windows`}>
                  <img alt={`Motif ${k + 1}`} src={`data:image/png;base64,${ex.views.top}`} style={{ borderColor: MOTIF_COLOURS[k % MOTIF_COLOURS.length] }} />
                  <figcaption>{k + 1}</figcaption>
                </figure>
              ))}
            </div>
            <ChartCanvas className="chart fill" paint={mixes} onPick={pick} />
            <p className="hint">
              Each {data.motifs.windowSeconds} s of contact drawn from above and grouped with similar ones ({data.motifs.embedding.method.toUpperCase()} + k-means,
              number of motifs chosen by silhouette). Bars: the share of each examination&apos;s windows in each motif.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
