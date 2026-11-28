import { type PointerEvent, useEffect, useRef } from "react";
import type { Dataset, Surface } from "../../lib/api";
import { Finger, Hint, MapPainter, Overlay, Path } from "../../lib/draw/mapPainter";

/** Drawing on the map with the mouse or a finger: down, each move, then up, in mm on the model. */
export type PenHandler = (phase: "down" | "move" | "up", at: { x: number; z: number }) => void;

export interface HeatRect { x0: number; z0: number; width: number; height: number }

/** Top-down map of the model (see lib/draw/mapPainter.ts). Redraws whenever a prop changes or it is resized. */
export default function MapCanvas({ dataset, surface, title, heat = null, heatRect = null, trails = {}, fingers = [],
  ghost = null, overlays = [], hint = null, showLumps = false, className = "map", onPen }: {
  dataset: Dataset; surface: Surface | null; title?: string; heat?: HTMLCanvasElement | null; heatRect?: HeatRect | null;
  trails?: Record<number, Path>; fingers?: Finger[]; ghost?: Path | null; overlays?: Overlay[]; hint?: Hint | null;
  showLumps?: boolean; className?: string; onPen?: PenHandler;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const painter = useRef<MapPainter | null>(null);

  useEffect(() => {
    const p = painter.current ??= new MapPainter(canvas.current!);
    p.setScene(dataset, surface);
    Object.assign(p, { heat, heatRect, trails, fingers, ghost, overlays, hint, showLumps });
    p.draw();
  });

  useEffect(() => {
    const observer = new ResizeObserver(() => painter.current?.draw());
    observer.observe(canvas.current!);
    return () => observer.disconnect();
  }, []);

  const pen = (e: PointerEvent, phase: "down" | "move" | "up") => {
    if (painter.current && onPen) onPen(phase, painter.current.toMm(e.clientX, e.clientY));
  };

  return (
    <div className={className}>
      {title !== undefined && <div className="map-title">{title}</div>}
      {onPen ? (
        <canvas ref={canvas} className="drawable"
          onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); pen(e, "down"); }}
          onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) pen(e, "move"); }}
          onPointerUp={(e) => pen(e, "up")} onPointerCancel={(e) => pen(e, "up")} />
      ) : <canvas ref={canvas} />}
    </div>
  );
}
