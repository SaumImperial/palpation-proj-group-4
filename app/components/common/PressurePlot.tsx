import { useEffect, useRef } from "react";
import type { Exam, Settings } from "../../lib/api";
import { PressurePainter } from "../../lib/draw/pressurePainter";

/** Pressure against time with a cursor at `time`. Click or drag to move playback. */
export default function PressurePlot({ exam, settings, time, onSeek }: {
  exam: Exam | null; settings: Settings; time: number; onSeek: (t: number) => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const painter = useRef<PressurePainter | null>(null);

  useEffect(() => {
    const p = painter.current ??= new PressurePainter(canvas.current!);
    p.setExam(exam, settings);
    p.setTime(time);
  }, [exam, settings, time]);

  useEffect(() => {
    const observer = new ResizeObserver(() => painter.current?.resized());
    observer.observe(canvas.current!);
    return () => observer.disconnect();
  }, []);

  const seek = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!exam || !painter.current) return;
    onSeek(painter.current.timeAt(e.clientX - e.currentTarget.getBoundingClientRect().left));
  };
  return (
    <div className="plot">
      <canvas ref={canvas}
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); seek(e); }}
        onPointerMove={(e) => { if (e.buttons & 1) seek(e); }} />
    </div>
  );
}
