import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react';
import { CONTACT_FORCE_N, bandColors } from '../lib/playback.js';

const HEIGHT = 72;
const PAD = { l: 30, r: 6, t: 8, b: 6 };
const Y_MAX_N = 6; // clip the rare spikes so presses stay readable

function hexAlpha(hex, a) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

/**
 * Force of each finger over the whole session as thin traces with a moving
 * cursor, on a faint band background (light / medium / deep). Click or drag
 * to seek. The cursor is drawn on its own canvas so the curves are painted
 * once per session.
 */
const ForceTimeline = forwardRef(function ForceTimeline({ series, duration, colors, onSeek, isDark = false, bands = null }, ref) {
  const ink = isDark ? 'rgba(232,237,243,0.9)' : 'rgba(15,20,25,0.8)';
  const faint = isDark ? 'rgba(255,255,255,0.09)' : 'rgba(0,0,0,0.08)';
  const label = isDark ? 'rgba(169,178,191,0.9)' : 'rgba(75,85,99,0.9)';
  const bandFill = bandColors(isDark);
  const curvesRef = useRef(null);
  const cursorRef = useRef(null);
  const timeRef = useRef(0);

  const drawCursor = () => {
    const c = cursorRef.current;
    if (!c) return;
    const ctx = c.getContext('2d');
    const w = c.width / devicePixelRatio;
    const h = c.height / devicePixelRatio;
    ctx.clearRect(0, 0, w, h);
    if (!duration) return;
    const x = PAD.l + ((w - PAD.l - PAD.r) * timeRef.current) / duration;
    ctx.strokeStyle = ink;
    ctx.lineWidth = 1.25;
    ctx.beginPath();
    ctx.moveTo(x, PAD.t - 4);
    ctx.lineTo(x, h - PAD.b);
    ctx.stroke();
    // current force markers at the cursor
    if (series) {
      const plotH = h - PAD.t - PAD.b;
      series.forEach((s, idx) => {
        let lo = 0;
        let hi = s.timestamps_s.length - 1;
        while (lo < hi) {
          const mid = (lo + hi + 1) >> 1;
          if (s.timestamps_s[mid] <= timeRef.current) lo = mid;
          else hi = mid - 1;
        }
        const y = PAD.t + plotH * (1 - Math.min(s.force_n[lo], Y_MAX_N) / Y_MAX_N);
        ctx.fillStyle = colors[idx];
        ctx.beginPath();
        ctx.arc(x, y, 3, 0, Math.PI * 2);
        ctx.fill();
      });
    }
  };

  useImperativeHandle(ref, () => ({
    setTime(t) {
      timeRef.current = t;
      drawCursor();
    },
  }));

  useEffect(() => {
    const c = curvesRef.current;
    const k = cursorRef.current;
    if (!c || !k) return undefined;
    const draw = () => {
      const w = c.clientWidth;
      [c, k].forEach((el) => {
        el.width = Math.round(w * devicePixelRatio);
        el.height = Math.round(HEIGHT * devicePixelRatio);
        el.getContext('2d').setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
      });
      const ctx = c.getContext('2d');
      ctx.clearRect(0, 0, w, HEIGHT);
      if (!series || !duration) return;
      const plotW = w - PAD.l - PAD.r;
      const plotH = HEIGHT - PAD.t - PAD.b;
      const fmax = Math.max(1, ...series.map((s) => Math.max(...s.force_n)));
      const ymax = Math.min(fmax, Y_MAX_N);
      const yOf = (f) => PAD.t + plotH * (1 - Math.min(f, ymax) / ymax);
      // faint band fills, then their lower edges
      const defs = bands && bands.length ? bands : [{ band: 'light', low: CONTACT_FORCE_N, high: null }];
      defs.forEach((b) => {
        if (b.low >= ymax) return;
        const top = yOf(b.high == null ? ymax : Math.min(b.high, ymax));
        const bottom = yOf(b.low);
        ctx.fillStyle = hexAlpha(bandFill[b.band] || bandFill.light, isDark ? 0.06 : 0.08);
        ctx.fillRect(PAD.l, top, plotW, bottom - top);
      });
      ctx.strokeStyle = faint;
      ctx.lineWidth = 1;
      ctx.font = '10px Inter, system-ui, sans-serif';
      ctx.fillStyle = label;
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      [0, ...defs.map((b) => b.low)].forEach((e) => {
        if (e > ymax) return;
        const y = yOf(e);
        ctx.beginPath();
        ctx.moveTo(PAD.l, y);
        ctx.lineTo(w - PAD.r, y);
        ctx.stroke();
        ctx.fillText(`${e} N`, PAD.l - 5, y);
      });
      series.forEach((s, idx) => {
        ctx.strokeStyle = colors[idx];
        ctx.lineWidth = 1.2;
        ctx.globalAlpha = 0.95;
        ctx.beginPath();
        const n = s.timestamps_s.length;
        const step = Math.max(1, Math.floor(n / (plotW * 2)));
        for (let i = 0; i < n; i += step) {
          const x = PAD.l + (plotW * s.timestamps_s[i]) / duration;
          const y = yOf(s.force_n[i]);
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.stroke();
        ctx.globalAlpha = 1;
      });
      drawCursor();
    };
    draw();
    const ro = new ResizeObserver(draw);
    ro.observe(c);
    return () => ro.disconnect();
  }, [series, duration, colors.join(), isDark, bands]);

  const seekFromEvent = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const frac = (e.clientX - rect.left - PAD.l) / (rect.width - PAD.l - PAD.r);
    onSeek(Math.min(1, Math.max(0, frac)) * duration);
  };

  return (
    <div
      className="force-timeline"
      role="slider"
      aria-label="Force over time; click to seek"
      aria-valuemin={0}
      aria-valuemax={duration}
      aria-valuenow={timeRef.current}
      tabIndex={0}
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture(e.pointerId);
        seekFromEvent(e);
      }}
      onPointerMove={(e) => {
        if (e.buttons & 1) seekFromEvent(e);
      }}
    >
      <canvas ref={curvesRef} style={{ height: HEIGHT }} />
      <canvas ref={cursorRef} style={{ height: HEIGHT }} />
    </div>
  );
});

export default ForceTimeline;
