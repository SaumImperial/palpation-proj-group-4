import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react';
import { CONTACT_FORCE_N } from './FingerPathPlot.jsx';

const HEIGHT = 56;
const PAD = { l: 4, r: 4, t: 6, b: 4 };

/**
 * Force of each finger over the whole session as a sparkline, with a moving
 * cursor. Click or drag to seek. The cursor is drawn on its own canvas so the
 * curves are painted once per session.
 */
const ForceTimeline = forwardRef(function ForceTimeline({ series, duration, colors, onSeek, isDark = false, bands = null }, ref) {
  const ink = isDark ? 'rgba(240,239,236,0.85)' : 'rgba(11,11,11,0.75)';
  const faint = isDark ? 'rgba(255,255,255,0.12)' : 'rgba(0,0,0,0.1)';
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
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(x, PAD.t - 3);
    ctx.lineTo(x, h - PAD.b);
    ctx.stroke();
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
      const ymax = Math.min(fmax, 6); // clip the rare spikes so presses stay readable
      // band edges (or the contact threshold when bands are unknown)
      const edges = bands && bands.length ? bands.map((b) => b.low) : [CONTACT_FORCE_N];
      ctx.strokeStyle = faint;
      ctx.lineWidth = 1;
      edges.forEach((e) => {
        if (e > ymax) return;
        const yThr = PAD.t + plotH * (1 - e / ymax);
        ctx.beginPath();
        ctx.moveTo(PAD.l, yThr);
        ctx.lineTo(w - PAD.r, yThr);
        ctx.stroke();
      });
      series.forEach((s, idx) => {
        ctx.strokeStyle = colors[idx];
        ctx.lineWidth = 1.2;
        ctx.globalAlpha = 0.9;
        ctx.beginPath();
        const n = s.timestamps_s.length;
        const step = Math.max(1, Math.floor(n / (plotW * 2)));
        for (let i = 0; i < n; i += step) {
          const x = PAD.l + (plotW * s.timestamps_s[i]) / duration;
          const y = PAD.t + plotH * (1 - Math.min(s.force_n[i], ymax) / ymax);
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
