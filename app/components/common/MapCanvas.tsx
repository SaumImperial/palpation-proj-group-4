import { useEffect, useRef } from "react";
import type { Dataset, Surface } from "../../lib/api";
import { Finger, Hint, MapPainter, Overlay, Path } from "../../lib/draw/mapPainter";

export interface HeatRect { x0: number; z0: number; width: number; height: number }

/** Top-down map of the model (see lib/draw/mapPainter.ts). Redraws whenever a prop changes or it is resized. */
export default function MapCanvas({ dataset, surface, title, heat = null, heatRect = null, trails = {}, fingers = [],
  ghost = null, overlays = [], hint = null, showLumps = false, className = "map" }: {
  dataset: Dataset; surface: Surface | null; title?: string; heat?: HTMLCanvasElement | null; heatRect?: HeatRect | null;
  trails?: Record<number, Path>; fingers?: Finger[]; ghost?: Path | null; overlays?: Overlay[]; hint?: Hint | null;
  showLumps?: boolean; className?: string;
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

  return (
    <div className={className}>
      {title !== undefined && <div className="map-title">{title}</div>}
      <canvas ref={canvas} />
    </div>
  );
}
