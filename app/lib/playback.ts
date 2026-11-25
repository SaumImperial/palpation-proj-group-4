// Playback clock: the single source of "now" for a tab. React components read it with useClock().

import { useSyncExternalStore } from "react";

/** Position runs from 0 to span. `rate` converts real seconds into position units. */
export class Clock {
  span = 1; position = 0; speed = 1; rate = 1;
  private frame = 0;
  private last = 0;
  private listeners = new Set<() => void>();
  private snapshot = { position: 0, playing: false, span: 1 };

  subscribe = (fn: () => void): (() => void) => { this.listeners.add(fn); return () => { this.listeners.delete(fn); }; };
  /** The same object until something changes (what useSyncExternalStore needs). */
  get state() { return this.snapshot; }
  private emit(): void {
    this.snapshot = { position: this.position, playing: this.playing, span: this.span };
    this.listeners.forEach((l) => l());
  }

  get playing(): boolean { return this.frame !== 0; }

  setSpan(span: number, rate = 1): void {
    this.pause();
    this.span = Math.max(span, 1e-6); this.rate = rate;
    this.seek(0);
  }

  play(): void {
    if (this.playing) return;
    if (this.position >= this.span) this.position = 0;
    this.last = performance.now();
    const tick = (now: number) => {
      const step = (now - this.last) / 1000;
      this.last = now;
      this.seek(this.position + step * this.speed * this.rate);
      if (this.position >= this.span) { this.frame = 0; this.emit(); return; }
      this.frame = requestAnimationFrame(tick);
    };
    this.frame = requestAnimationFrame(tick);
    this.emit();
  }

  pause(): void {
    if (!this.playing) return;
    cancelAnimationFrame(this.frame);
    this.frame = 0;
    this.emit();
  }

  toggle(): void { this.playing ? this.pause() : this.play(); }

  seek(position: number): void {
    this.position = Math.min(Math.max(position, 0), this.span);
    this.emit();
  }
}


/** Re-render on every tick of this clock; returns its position, whether it is playing, and its span. */
export function useClock(clock: Clock) {
  return useSyncExternalStore(clock.subscribe, () => clock.state, () => clock.state);
}
