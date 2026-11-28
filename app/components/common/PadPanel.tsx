import { useEffect, useRef, useState } from "react";
import type { Dataset, Exam } from "../../lib/api";
import { frameIndexAt, PadPainter } from "../../lib/draw/padPainter";
import { guard } from "../../lib/log";
import { state } from "../../lib/state";
import { HANDS, valueAt } from "../../lib/timeline";

/**
 * What the pressure pad under the model feels right now, following playback: the same picture as the
 * 2D view's "Pressure pad" layer, drawn on its own so it can sit beside the 3D model. Head at the top,
 * the breast circles dashed, the fingertips drawn over it (bigger when touching).
 */
export default function PadPanel({ exam, dataset, time, active }: {
  exam: Exam | null; dataset: Dataset; time: number; active: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const painter = useRef<PadPainter | null>(null);
  const [frames, setFrames] = useState<Uint8Array | null>(null);
  const [loading, setLoading] = useState(false);
  const hasPad = !!exam?.hasPad;

  useEffect(() => {
    let current = true;
    setFrames(null);
    if (!active || !exam?.hasPad) { setLoading(false); return; }
    setLoading(true);
    guard(async () => {
      try {
        const f = await state.padFrames(exam.id);
        if (current) setFrames(f);
      } finally {
        if (current) setLoading(false);
      }
    });
    return () => { current = false; };
  }, [active, exam?.id, exam?.hasPad, dataset.version]);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!canvas.current) return;
    const p = painter.current ??= new PadPainter(canvas.current);
    p.setScene(dataset.pad, dataset.breasts, dataset.settings);
    p.setFrames(frames, exam?.samples.t ?? []);
    p.setTime(time);
    const c = exam?.samples, s = dataset.settings;
    p.fingers = c ? HANDS.map((h) => ({ hand: h, x: valueAt(c.t, c[`x${h}`], time), z: valueAt(c.t, c[`z${h}`], time),
                                         touching: valueAt(c.t, c[`f${h}`], time) >= s.contactForce })) : [];
    p.draw();
  });

  useEffect(() => {
    if (!canvas.current) return;
    const observer = new ResizeObserver(() => painter.current?.draw());
    observer.observe(canvas.current);
    return () => observer.disconnect();
  }, [hasPad]);

  if (!exam) return null;
  const [low, high] = dataset.settings.padColours;
  let pressing = 0;
  if (frames) {
    const size = dataset.pad.rows * dataset.pad.cols, i = frameIndexAt(exam.samples.t, time) * size;
    for (let k = i, end = Math.min(frames.length, i + size); k < end; k += 1) if (frames[k] > 0) pressing += 1;
  }
  return (
    <div className="pad-panel">
      <h4>Pressure pad<span className="grow" />
        {hasPad && frames && <span className="hint" title="Pad cells that feel a rise in the frame on screen">{pressing} cells</span>}
      </h4>
      {hasPad ? (
        <>
          <div className="pad-box" style={{ aspectRatio: `${dataset.pad.cols} / ${dataset.pad.rows}` }}
            title="What the pressure pad under the model feels right now. Head at the top; dashed circles are the breasts; dots are the fingertips.">
            <canvas ref={canvas} />
            {loading && <span className="pad-note">Loading the pad frames…</span>}
          </div>
          <div className="pad-key hint">
            <span>small rise</span>
            <i style={{ background: `linear-gradient(to right, ${low}, ${high})` }} />
            <span>large rise</span>
          </div>
        </>
      ) : (
        <p className="hint">This examination has no pressure-pad data in this version.</p>
      )}
    </div>
  );
}
