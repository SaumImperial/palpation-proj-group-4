import { useEffect, useMemo, useRef, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { decodePadFrames, getFingerPath, getMesh, getPadFrames, getSites, padFrameGrid, videoUrl } from '../api.js';
import { formatDate, formatDuration } from '../lib/format.js';
import { BAND_ORDER, CONTACT_FORCE_N, PALPATED_RADIUS_MM, bandColors, bandFor, bandShares, frameAt, toWorld } from '../lib/playback.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme, colorscale } from '../lib/theme.js';
import ForceTimeline from './ForceTimeline.jsx';
import SegmentedControl from './SegmentedControl.jsx';
import StatePanel from './StatePanel.jsx';
import Viewer3D from './Viewer3D.jsx';

const Plot = createPlotlyComponent(Plotly);

const SPEEDS = [
  { value: 1, label: '1×' },
  { value: 4, label: '4×' },
  { value: 10, label: '10×' },
];
const FINGER_ORDER = ['left', 'right']; // fixed categorical order: left = series 0 (circle), right = series 1 (square)

function Toggle({ label, value, onChange, options }) {
  return (
    <div className="menu-row">
      <span>{label}</span>
      <SegmentedControl options={options} value={value} onChange={onChange} label={label} />
    </div>
  );
}

/**
 * The review screen's hero: the 3D player with a live scorecard. The 3D
 * scene (Viewer3D) reads the shared clock (timeRef) every frame; this
 * component owns the clock, the transport controls, the timeline, and the
 * DOM readouts it updates imperatively, so playback never re-renders React.
 */
export default function Path3DPlot({ sessionId, session, isDark, hasTracking, hasPad }) {
  const [view, setView] = useState('both');
  const [showMesh, setShowMesh] = useState(true);
  const [translucent, setTranslucent] = useState(false);
  const [showAllContacts, setShowAllContacts] = useState(false);
  const [dent, setDent] = useState(true);
  const [paint, setPaint] = useState(true);
  const [showPattern, setShowPattern] = useState(true);
  const [camera, setCamera] = useState('front');
  const [zoomReq, setZoomReq] = useState({ n: 0, factor: 1 });
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(4);
  const playingRef = useRef(false);
  playingRef.current = playing;
  const [finalCoverage, setFinalCoverage] = useState(null);
  const [videoOffset, setVideoOffset] = useState(session && session.video_offset_s ? session.video_offset_s : 0);
  const videoRef = useRef(null);
  const videoOffsetRef = useRef(videoOffset);
  videoOffsetRef.current = videoOffset;

  const fingers = view === 'both' ? FINGER_ORDER : [view];
  const paths = useAsync(() => Promise.all(fingers.map((f) => getFingerPath(sessionId, f))), [sessionId, view]);
  const sitesState = useAsync(() => getSites(sessionId, view).catch(() => null), [sessionId, view]);
  const mesh = useAsync(() => getMesh().catch((err) => (err.status === 404 ? null : Promise.reject(err))), []);
  const pad = useAsync(
    () => (hasPad === false ? Promise.resolve(null) : getPadFrames(sessionId).then(decodePadFrames).catch((err) => (err.status === 404 ? null : Promise.reject(err)))),
    [sessionId, hasPad],
  );
  const t = chartTheme(isDark);
  const bands = bandColors(isDark);

  const timeRef = useRef(0);
  const rafRef = useRef(0);
  const scrubRef = useRef(null);
  const clockRef = useRef(null);
  const forceRefs = useRef({});
  const bandRefs = useRef({});
  const timelineRef = useRef(null);
  const coverageRef = useRef(null);
  const sitesSoFarRef = useRef(null);
  const padGdRef = useRef(null);

  const duration = paths.data ? Math.max(...paths.data.map((d) => d.timestamps_s[d.timestamps_s.length - 1])) : 0;
  const offset = (paths.data && paths.data[0].model_offset_mm) || [0, 0, 0];
  const offsetKey = offset.join(',');
  const colors = fingers.map((f) => t.series[FINGER_ORDER.indexOf(f)]);
  const shares = useMemo(() => bandShares(paths.data), [paths.data]);
  const siteStarts = useMemo(() => (sitesState.data ? sitesState.data.sites.map((s) => s.t_start) : []), [sitesState.data]);

  // ---- model geometry in world coordinates + first-contact time per vertex ----
  const geom = useMemo(() => {
    if (!mesh.data || !paths.data) return null;
    const vs = mesh.data.vertices;
    const n = vs.length;
    const wx = new Float32Array(n);
    const wy = new Float32Array(n);
    const wz = new Float32Array(n);
    for (let v = 0; v < n; v += 1) {
      const [x, y, z] = toWorld(vs[v][0] + offset[0], vs[v][1] + offset[1], vs[v][2] + offset[2]);
      wx[v] = x;
      wy[v] = y;
      wz[v] = z;
    }
    const index = new Uint32Array(mesh.data.faces.length * 3);
    mesh.data.faces.forEach((f, k) => {
      index[3 * k] = f[0];
      index[3 * k + 1] = f[2];
      index[3 * k + 2] = f[1];
    });
    const cell = PALPATED_RADIUS_MM;
    const buckets = new Map();
    for (let v = 0; v < n; v += 1) {
      const key = `${Math.floor(wx[v] / cell)},${Math.floor(wz[v] / cell)}`;
      let b = buckets.get(key);
      if (!b) buckets.set(key, (b = []));
      b.push(v);
    }
    const firstContact = new Float32Array(n).fill(Infinity);
    const r2 = cell * cell;
    paths.data.forEach((d) => {
      for (let i = 0; i < d.force_n.length; i += 1) {
        if (d.force_n[i] < CONTACT_FORCE_N) continue;
        const [fx, fy, fz] = toWorld(d.x_mm[i], d.y_mm[i], d.z_mm[i]);
        const time = d.timestamps_s[i];
        const cx = Math.floor(fx / cell);
        const cz = Math.floor(fz / cell);
        for (let a = -1; a <= 1; a += 1) {
          for (let b = -1; b <= 1; b += 1) {
            const bucket = buckets.get(`${cx + a},${cz + b}`);
            if (!bucket) continue;
            for (const v of bucket) {
              if (firstContact[v] <= time) continue;
              const dx = wx[v] - fx;
              const dz = wz[v] - fz;
              if (dx * dx + dz * dz <= r2 && wy[v] >= fy - 10) firstContact[v] = time;
            }
          }
        }
      }
    });
    const region = mesh.data.breast_region || null;
    const regionIdx = [];
    if (region) for (let v = 0; v < n; v += 1) if (region[v]) regionIdx.push(v);
    let finalCovered = 0;
    for (const v of regionIdx) if (firstContact[v] < Infinity) finalCovered += 1;
    return { wx, wy, wz, index, firstContact, region, regionIdx, finalPct: regionIdx.length ? (100 * finalCovered) / regionIdx.length : null };
  }, [mesh.data, paths.data, offsetKey]);

  useEffect(() => {
    setFinalCoverage(geom ? geom.finalPct : null);
  }, [geom]);

  // ---- per-frame DOM/pad updates (the 3D scene reads timeRef itself) ----
  const render = (time) => {
    if (!paths.data) return;
    fingers.forEach((finger, idx) => {
      const d = paths.data[idx];
      const i = frameAt(d.timestamps_s, time);
      const el = forceRefs.current[finger];
      if (el) el.textContent = `${d.force_n[i].toFixed(2)} N`;
      const bel = bandRefs.current[finger];
      if (bel) {
        const band = bandFor(d.force_n[i], d.pressure_bands);
        bel.textContent = band || 'no contact';
        bel.style.background = band ? bands[band] : 'transparent';
        bel.style.color = band ? (band === 'light' ? '#2b1a05' : '#fff') : 'var(--muted)';
      }
    });
    if (pad.data && padGdRef.current && padGdRef.current._fullLayout) {
      const k = frameAt(pad.data.timestamps_s, time);
      Plotly.restyle(padGdRef.current, { z: [padFrameGrid(pad.data, k)] }, [0]);
    }
    if (geom && coverageRef.current && geom.regionIdx.length) {
      let covered = 0;
      for (const v of geom.regionIdx) if (geom.firstContact[v] <= time) covered += 1;
      coverageRef.current.textContent = `${((100 * covered) / geom.regionIdx.length).toFixed(0)}`;
    }
    if (sitesSoFarRef.current) {
      let n = 0;
      while (n < siteStarts.length && siteStarts[n] <= time) n += 1;
      sitesSoFarRef.current.textContent = String(n);
    }
    const vid = videoRef.current;
    if (vid && vid.readyState >= 1) {
      const target = time + videoOffsetRef.current;
      if (target < 0 || target > (vid.duration || Infinity)) {
        if (!vid.paused) vid.pause();
      } else {
        if (Math.abs(vid.currentTime - target) > 0.35) vid.currentTime = target;
        if (playingRef.current && vid.paused) vid.play().catch(() => {});
        if (!playingRef.current && !vid.paused) vid.pause();
      }
    }
    if (clockRef.current) clockRef.current.textContent = formatDuration(time);
    if (timelineRef.current) timelineRef.current.setTime(time);
    if (scrubRef.current && document.activeElement !== scrubRef.current) scrubRef.current.value = String(time);
  };

  useEffect(() => {
    const vid = videoRef.current;
    if (vid) {
      vid.playbackRate = Math.min(16, speed);
      if (!playing && !vid.paused) vid.pause();
    }
  }, [playing, speed]);

  useEffect(() => {
    if (!playing) return undefined;
    let last = performance.now();
    const tick = (now) => {
      timeRef.current += ((now - last) / 1000) * speed;
      last = now;
      if (timeRef.current >= duration) {
        timeRef.current = duration;
        render(timeRef.current);
        setPlaying(false);
        return;
      }
      render(timeRef.current);
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [playing, speed, duration, paths.data, pad.data, geom, siteStarts]);

  useEffect(() => {
    timeRef.current = 0;
    setPlaying(false);
  }, [sessionId, view]);

  useEffect(() => {
    const id = requestAnimationFrame(() => render(timeRef.current));
    return () => cancelAnimationFrame(id);
  }, [paths.data, pad.data, geom, siteStarts, isDark]);

  const seek = (value) => {
    timeRef.current = Math.min(Math.max(0, value), duration);
    render(timeRef.current);
  };
  const zoomBy = (factor) => setZoomReq((z) => ({ n: z.n + 1, factor }));
  const shareTotal = shares ? BAND_ORDER.reduce((a, b) => a + shares[b], 0) : 0;
  const bandDefs = paths.data ? paths.data[0].pressure_bands : [];

  return (
    <StatePanel {...paths} skeletonHeight={560} unavailableText="The 3D path for this recording is not available yet." notFoundText={hasTracking === false ? 'This recording has no finger tracking.' : 'No path data for this recording.'}>
      {paths.data && (
        <section className="review">
          <div className="review-grid">
            <div className="viewer-stage">
              <Viewer3D
                geom={geom}
                paths={paths.data}
                colors={colors}
                navel={paths.data[0].navel_mm}
                timeRef={timeRef}
                showMesh={showMesh}
                dent={dent}
                paint={paint}
                showContacts={showAllContacts}
                preset={camera}
                zoomReq={zoomReq}
                opacity={translucent ? 0.28 : 1}
                isDark={isDark}
                sites={showPattern && sitesState.data ? sitesState.data.sites : null}
              />
              <div className="stage-overlay">
                <div className="stage-tl">
                  <details className="menu glass">
                    <summary>View</summary>
                    <div className="menu-panel">
                      <Toggle label="Fingers" value={view} onChange={setView} options={[{ value: 'both', label: 'Both' }, { value: 'left', label: 'Left' }, { value: 'right', label: 'Right' }]} />
                      <Toggle
                        label="Model"
                        value={!showMesh || !mesh.data ? 'off' : translucent ? 'glass' : 'on'}
                        onChange={(v) => {
                          setShowMesh(v !== 'off');
                          setTranslucent(v === 'glass');
                        }}
                        options={[{ value: 'on', label: 'Solid', disabled: mesh.data === null }, { value: 'glass', label: 'Translucent', disabled: mesh.data === null }, { value: 'off', label: 'Off' }]}
                      />
                      <Toggle label="Tissue dents" value={dent ? 'on' : 'off'} onChange={(v) => setDent(v === 'on')} options={[{ value: 'on', label: 'On' }, { value: 'off', label: 'Off' }]} />
                      <Toggle label="Palpated tint" value={paint ? 'on' : 'off'} onChange={(v) => setPaint(v === 'on')} options={[{ value: 'on', label: 'On' }, { value: 'off', label: 'Off' }]} />
                      <Toggle label="Search pattern" value={showPattern ? 'on' : 'off'} onChange={(v) => setShowPattern(v === 'on')} options={[{ value: 'on', label: 'On' }, { value: 'off', label: 'Off' }]} />
                      <Toggle label="All contacts" value={showAllContacts ? 'on' : 'off'} onChange={(v) => setShowAllContacts(v === 'on')} options={[{ value: 'on', label: 'On' }, { value: 'off', label: 'Off' }]} />
                    </div>
                  </details>
                  <SegmentedControl options={[{ value: 'front', label: 'Front' }, { value: 'oblique', label: 'Oblique' }, { value: 'side', label: 'Side' }]} value={camera} onChange={setCamera} label="Camera" className="glass" />
                </div>
                <div className="stage-tr">
                  <button type="button" className="icon-btn" onClick={() => zoomBy(1.25)} aria-label="Zoom in" title="Zoom in">+</button>
                  <button type="button" className="icon-btn" onClick={() => zoomBy(0.8)} aria-label="Zoom out" title="Zoom out">−</button>
                </div>
                <div className="stage-bl">
                  <span className="key"><i style={{ background: t.series[0] }} /> left index</span>
                  <span className="key"><i className="square" style={{ background: t.series[1] }} /> right index</span>
                  <span className="key"><i style={{ background: t.palpated }} /> palpated</span>
                  {BAND_ORDER.map((b) => (
                    <span className="key" key={b}><i style={{ background: bands[b] }} /> {b}</span>
                  ))}
                </div>
              </div>
            </div>

            <aside className="scorecard" aria-label="Live scorecard">
              <div className="sc-id">
                <span className="big">{sessionId}</span>
                <span className="hint">{session ? formatDate(session.date) : ''}</span>
              </div>
              {session && (
                <div className="sc-meta">
                  <span>participant <b>{session.participant.id}</b></span>
                  <span>level <b>{session.participant.experience_level}</b></span>
                  <span>role <b>{session.participant.role}</b></span>
                  <span>duration <b>{formatDuration(session.duration_s)}</b></span>
                </div>
              )}
              <div className="sc-block">
                <h3>Now</h3>
                <div className="sc-live">
                  {fingers.map((f) => (
                    <div className="sc-finger" key={f}>
                      <span className="who"><i className={f === 'right' ? 'square' : ''} style={{ background: t.series[FINGER_ORDER.indexOf(f)] }} />{f} index</span>
                      <span className="n tabular" ref={(el) => { forceRefs.current[f] = el; }}>0.00 N</span>
                      <em ref={(el) => { bandRefs.current[f] = el; }} className="band-chip">no contact</em>
                    </div>
                  ))}
                </div>
              </div>
              <div className="sc-block">
                <h3>Progress</h3>
                <div className="sc-kpi" title="Share of the breast-mound surface within 12 mm of a press so far (geometric estimate)">
                  <span>palpated</span>
                  <span className="n tabular"><span ref={coverageRef}>0</span><span className="u">%{finalCoverage !== null ? ` of ${finalCoverage.toFixed(0)}` : ''}</span></span>
                </div>
                <div className="sc-kpi">
                  <span>palpation sites</span>
                  <span className="n tabular"><span ref={sitesSoFarRef}>0</span><span className="u">{sitesState.data ? ` of ${sitesState.data.n_sites}` : ''}</span></span>
                </div>
              </div>
              {shares && shareTotal > 0 && (
                <div className="sc-block">
                  <h3>Pressure, whole session</h3>
                  <div className="share-bar" role="img" aria-label="Share of contact time per pressure band">
                    {BAND_ORDER.map((b) => (
                      <i key={b} style={{ width: `${(100 * shares[b]) / shareTotal}%`, background: bands[b] }} />
                    ))}
                  </div>
                  <div className="share-legend">
                    {BAND_ORDER.map((b) => {
                      const def = bandDefs.find((x) => x.band === b);
                      return (
                        <span key={b}><i style={{ background: bands[b] }} />{b} {Math.round((100 * shares[b]) / shareTotal)}%{def ? <span className="hint"> · {def.high == null ? `≥${def.low}` : `${def.low}–${def.high}`} N</span> : null}</span>
                      );
                    })}
                  </div>
                </div>
              )}
              <div className="sc-block sc-video">
                <h3>Video {session && session.video_available ? <span className="hint">synced</span> : null}</h3>
                {session && session.video_available ? (
                  <>
                    <video ref={videoRef} className="sc-video-el" src={videoUrl(sessionId)} crossOrigin="use-credentials" muted playsInline preload="metadata" />
                    <label className="sc-offset">
                      <span>offset</span>
                      <input type="number" step="0.5" value={videoOffset} onChange={(e) => setVideoOffset(Number(e.target.value) || 0)} aria-label="video offset in seconds" />
                      <span className="hint">s · + when the video started before the sensors</span>
                    </label>
                  </>
                ) : (
                  <p className="hint" style={{ margin: 0 }}>No video mapped. Map one in data/metadata.csv (video_file, video_offset_s) and put the file under data/videos/.</p>
                )}
              </div>
              <div className="sc-block sc-pad">
                <h3>Pressure pad {pad.data ? <span className="hint">live</span> : null}</h3>
                {pad.data ? (
                  <Plot
                    data={[{ z: padFrameGrid(pad.data, 0), type: 'heatmap', colorscale: colorscale(t.ramp), zmin: 0, zmax: pad.data.vmax, zsmooth: 'best', showscale: false, hoverinfo: 'skip' }]}
                    onInitialized={(_, gd) => { padGdRef.current = gd; }}
                    onPurge={() => { padGdRef.current = null; }}
                    layout={baseLayout(isDark, { height: 190, margin: { l: 0, r: 0, t: 0, b: 0 }, xaxis: { visible: false, constrain: 'domain' }, yaxis: { visible: false, autorange: 'reversed', scaleanchor: 'x', scaleratio: 1, constrain: 'domain' } })}
                    config={{ displayModeBar: false, responsive: true, scrollZoom: false, staticPlot: true }}
                    useResizeHandler
                    style={{ width: '100%', height: 190 }}
                  />
                ) : (
                  <p className="hint" style={{ margin: 0 }}>{hasPad === false ? 'No pad in this recording.' : 'Pad frames not available.'}</p>
                )}
              </div>
            </aside>
          </div>

          <div className="transport">
            <button type="button" className="btn primary small" onClick={() => setPlaying((p) => !p)} aria-label={playing ? 'Pause' : 'Play'}>
              {playing ? '❚❚ Pause' : '▶ Play'}
            </button>
            <button type="button" className="btn small" onClick={() => { setPlaying(false); seek(0); }} aria-label="Restart">↺</button>
            <input ref={scrubRef} className="scrub" type="range" min="0" max={duration} step="0.05" defaultValue="0" aria-label="Playback position" onInput={(e) => seek(Number(e.target.value))} />
            <span className="clock tabular"><span ref={clockRef}>0:00</span> / {formatDuration(duration)}</span>
            <SegmentedControl options={SPEEDS} value={speed} onChange={setSpeed} label="Playback speed" />
          </div>
          <ForceTimeline ref={timelineRef} series={paths.data} duration={duration} colors={colors} isDark={isDark} bands={bandDefs} onSeek={(v) => { setPlaying(false); seek(v); }} />
          {mesh.data === null && <p className="hint">Breast model not loaded on this backend (run scripts/make_mesh.py); showing paths only.</p>}
        </section>
      )}
    </StatePanel>
  );
}
