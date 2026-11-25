import { useEffect } from "react";
import type { Settings } from "../../lib/api";
import { clockText } from "../../lib/format";
import { Clock, useClock } from "../../lib/playback";

/** Play / pause, restart, scrub slider, speed, and the "last X seconds" setting. Space bar plays or pauses. */
export default function PlaybackBar({ clock, settings, active, trail, onTrail,
  format = (p, span) => `${clockText(p)} / ${clockText(span)}` }: {
  clock: Clock; settings: Settings; active: boolean; trail: number; onTrail: (seconds: number) => void;
  format?: (position: number, span: number) => string;
}) {
  const { position, playing, span } = useClock(clock);

  // space bar, only for the tab on screen and not while typing
  useEffect(() => {
    if (!active) return;
    const key = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(e.target.tagName);
      if (e.code === "Space" && !typing) { e.preventDefault(); clock.toggle(); }
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [active, clock]);

  return (
    <div className="playback">
      <button className="primary play" title="Play or pause (space bar)" onClick={() => clock.toggle()}>
        {playing ? "⏸ Pause" : "▶ Play"}
      </button>
      <button onClick={() => clock.seek(0)}>⏮ Start</button>
      <input type="range" className="scrub" min={0} max={2000} value={Math.round((position / span) * 2000)}
        onChange={(e) => clock.seek((Number(e.target.value) / 2000) * span)} />
      <span className="time">{format(position, span)}</span>
      <select defaultValue="1" onChange={(e) => { clock.speed = Number(e.target.value); }}>
        {settings.speeds.map((v) => <option key={v} value={v}>{v}× speed</option>)}
      </select>
      <label title="How many seconds of recent finger path and heat to show">
        Show last{" "}
        <input type="number" className="trail" min={1} max={600} step={1} value={trail}
          onChange={(e) => { const v = Number(e.target.value); if (Number.isFinite(v) && v >= 1) onTrail(v); }} /> s
      </label>
    </div>
  );
}
