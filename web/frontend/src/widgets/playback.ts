// Playback clock (the single source of "now") and the bar of controls that drives it.

import { Settings } from "../api";
import { clockText, el } from "../dom";

/** Position runs from 0 to span. `rate` converts real seconds into position units. */
export class Clock {
  span = 1; position = 0; speed = 1; rate = 1;
  private frame = 0;
  private last = 0;
  onPosition: (position: number) => void = () => {};
  onPlaying: (playing: boolean) => void = () => {};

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
      if (this.position >= this.span) { this.frame = 0; this.onPlaying(false); return; }
      this.frame = requestAnimationFrame(tick);
    };
    this.frame = requestAnimationFrame(tick);
    this.onPlaying(true);
  }

  pause(): void {
    if (!this.playing) return;
    cancelAnimationFrame(this.frame);
    this.frame = 0;
    this.onPlaying(false);
  }

  toggle(): void { this.playing ? this.pause() : this.play(); }

  seek(position: number): void {
    this.position = Math.min(Math.max(position, 0), this.span);
    this.onPosition(this.position);
  }
}

/** Play / pause, restart, scrub slider, speed, and the "last X seconds" setting. */
export class PlaybackBar {
  readonly el: HTMLDivElement;
  private slider = el("input", { type: "range", min: "0", max: "2000", value: "0", class: "scrub" });
  private label = el("span", { class: "time" }, "0:00 / 0:00");
  private trail = el("input", { type: "number", min: "1", max: "600", step: "1", class: "trail" });
  formatter = (position: number, span: number) => `${clockText(position)} / ${clockText(span)}`;
  onTrail: () => void = () => {};

  constructor(readonly clock: Clock, settings: Settings) {
    const play = el("button", { class: "primary play", title: "Play or pause (space bar)", onclick: () => clock.toggle() }, "▶ Play");
    const start = el("button", { onclick: () => clock.seek(0) }, "⏮ Start");
    const speed = el("select", { onchange: () => { clock.speed = Number(speed.value); } },
      ...settings.speeds.map((v) => el("option", { value: String(v), selected: v === 1 }, `${v}× speed`)));
    this.trail.value = String(settings.defaultTrail);
    this.trail.title = "How many seconds of recent finger path and heat to show";
    this.trail.addEventListener("input", () => this.onTrail());
    this.slider.addEventListener("input", () => clock.seek((Number(this.slider.value) / 2000) * clock.span));
    clock.onPlaying = (on) => { play.textContent = on ? "⏸ Pause" : "▶ Play"; };
    this.el = el("div", { class: "playback" }, play, start, this.slider, this.label, speed,
      el("label", {}, "Show last ", this.trail, " s"));
  }

  get trailSeconds(): number {
    const v = Number(this.trail.value);
    return Number.isFinite(v) && v >= 1 ? v : 1;
  }

  /** Call from the clock's onPosition so the slider and time label follow playback. */
  show(position: number): void {
    this.slider.value = String(Math.round((position / this.clock.span) * 2000));
    this.label.textContent = this.formatter(position, this.clock.span);
  }
}

/** Space bar plays or pauses, but only for the tab that is on screen and not while typing. */
export function spaceToggles(view: HTMLElement, clock: Clock): void {
  document.addEventListener("keydown", (e) => {
    const typing = e.target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(e.target.tagName);
    if (e.code === "Space" && !typing && view.offsetParent !== null) { e.preventDefault(); clock.toggle(); }
  });
}
