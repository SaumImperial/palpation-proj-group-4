import { useEffect, useRef, useState } from "react";
import { Mark, markAt } from "../../lib/draw/charts";

export type Paint = (ctx: CanvasRenderingContext2D, w: number, h: number) => Mark[];
const FONT = "14px system-ui, -apple-system, sans-serif";

/** A canvas chart that redraws when `paint` changes or it is resized, with a hover label and click-to-pick. */
export default function ChartCanvas({ paint, onPick, className = "chart" }: {
  paint: Paint; onPick?: (id: string) => void; className?: string;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const marks = useRef<Mark[]>([]);
  const paintRef = useRef(paint);
  const [tip, setTip] = useState<{ text: string; x: number; y: number } | null>(null);
  paintRef.current = paint;

  const draw = () => {
    const c = canvas.current;
    if (!c) return;
    const ratio = window.devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight;
    if (!w || !h) return;
    c.width = Math.round(w * ratio);
    c.height = Math.round(h * ratio);
    const ctx = c.getContext("2d")!;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.font = FONT;
    marks.current = paintRef.current(ctx, w, h);
  };

  useEffect(draw, [paint]);
  useEffect(() => {
    const observer = new ResizeObserver(draw);
    observer.observe(canvas.current!);
    return () => observer.disconnect();
  }, []);

  const at = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    return markAt(marks.current, e.clientX - box.left, e.clientY - box.top);
  };
  return (
    <div className={className}>
      <canvas ref={canvas}
        style={{ cursor: tip && onPick ? "pointer" : undefined }}
        onMouseMove={(e) => {
          const m = at(e);
          setTip(m ? { text: m.tip, x: Math.min(m.x + 10, e.currentTarget.clientWidth - 150), y: Math.max(m.y - 34, 0) } : null);
        }}
        onMouseLeave={() => setTip(null)}
        onClick={(e) => { const m = at(e); if (m && onPick) onPick(m.id); }} />
      {tip && <div className="chart-tip" style={{ left: tip.x, top: tip.y }}>{tip.text}</div>}
    </div>
  );
}
