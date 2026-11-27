// Turning numbers into colours for the map overlays.

import { GridInfo, Surface } from "./api";

const SKIN = [236, 204, 182];

export function rgb(hex: string): [number, number, number] {
  const h = hex.replace("#", "");
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

/** A small canvas with one pixel per coverage cell (rows = X, columns = Z). */
export function cellCanvas(grid: Pick<GridInfo, "nx" | "nz">): { canvas: HTMLCanvasElement; ctx: CanvasRenderingContext2D; image: ImageData } {
  const canvas = document.createElement("canvas");
  canvas.width = grid.nz;
  canvas.height = grid.nx;
  const ctx = canvas.getContext("2d")!;
  return { canvas, ctx, image: ctx.createImageData(grid.nz, grid.nx) };
}

/** Yellow to red by seconds of recent contact; clear where untouched. */
export function paintRecent(image: ImageData, dwell: Float32Array, fullAt = 1.0): void {
  const px = image.data;
  for (let i = 0; i < dwell.length; i++) {
    const a = Math.min(dwell[i] / fullAt, 1);
    px[i * 4] = 255 + a * (215 - 255);
    px[i * 4 + 1] = 225 + a * (25 - 225);
    px[i * 4 + 2] = 70 + a * (28 - 70);
    px[i * 4 + 3] = dwell[i] > 0 ? 120 + 110 * a : 0;
  }
}

/** Pale to dark green where examined; blue where a breast cell was missed. */
export function paintCoverage(image: ImageData, dwell: ArrayLike<number>, examined: (i: number) => boolean,
                              grid: GridInfo, missed: [number, number, number] | null, fullAt = 1.5): void {
  const px = image.data;
  for (let i = 0; i < dwell.length; i++) {
    if (examined(i)) {
      const a = Math.min(dwell[i] / fullAt, 1);
      px[i * 4] = 186 + a * (0 - 186);
      px[i * 4 + 1] = 228 + a * (109 - 228);
      px[i * 4 + 2] = 179 + a * (44 - 179);
      px[i * 4 + 3] = 200;
    } else if (missed && grid.anyBreast[i]) {
      px[i * 4] = missed[0]; px[i * 4 + 1] = missed[1]; px[i * 4 + 2] = missed[2]; px[i * 4 + 3] = 150;
    } else {
      px[i * 4 + 3] = 0;
    }
  }
}

/** Skin-coloured shaded picture of the model surface, lit from the head end. */
export function hillshade(s: Surface): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = s.nz;
  canvas.height = s.nx;
  const ctx = canvas.getContext("2d")!;
  const image = ctx.createImageData(s.nz, s.nx);
  const h = (i: number, j: number) => s.height[Math.min(Math.max(i, 0), s.nx - 1) * s.nz + Math.min(Math.max(j, 0), s.nz - 1)];
  const light = [-0.55, 0.7, -0.45];
  const norm = Math.hypot(light[0], light[1], light[2]);
  for (let i = 0; i < s.nx; i++) {
    for (let j = 0; j < s.nz; j++) {
      const gx = (h(i + 1, j) - h(i - 1, j)) / (2 * s.dx);
      const gz = (h(i, j + 1) - h(i, j - 1)) / (2 * s.dz);
      let shade = (-gx * light[0] + light[1] - gz * light[2]) / norm / Math.sqrt(gx * gx + 1 + gz * gz);
      shade = 0.5 + 0.5 * Math.min(Math.max(shade, 0), 1);
      const k = (i * s.nz + j) * 4;
      image.data[k] = SKIN[0] * shade; image.data[k + 1] = SKIN[1] * shade; image.data[k + 2] = SKIN[2] * shade;
      image.data[k + 3] = !s.body || s.body[i * s.nz + j] ? 255 : 0;
    }
  }
  ctx.putImageData(image, 0, 0);
  return canvas;
}

/** Pale to dark purple by how far each pad sensor has risen; clear where it has not. */
export function paintPad(image: ImageData, frame: Uint8Array, low: [number, number, number],
                         high: [number, number, number], fullAt: number): void {
  const px = image.data;
  for (let i = 0; i < frame.length; i++) {
    const a = Math.min(frame[i] / fullAt, 1);
    px[i * 4] = low[0] + a * (high[0] - low[0]);
    px[i * 4 + 1] = low[1] + a * (high[1] - low[1]);
    px[i * 4 + 2] = low[2] + a * (high[2] - low[2]);
    px[i * 4 + 3] = frame[i] > 0 ? 110 + 130 * a : 0;
  }
}
