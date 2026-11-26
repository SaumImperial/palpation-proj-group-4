import { useEffect, useMemo, useRef, useState } from 'react';
import Plotly from 'plotly.js-dist-min';
import createPlotlyComponent from 'react-plotly.js/factory';
import { assignVideo, decodePadFrames, getFingerPath, getMesh, getPadFrames, getSites, listVideos, padFrameGrid, videoUrl } from '../lib/api.js';
import { formatDuration } from '../lib/format.js';
import { BAND_ORDER, CONTACT_FORCE_N, PALPATED_RADIUS_MM, bandColors, bandFor, bandShares, frameAt, toWorld } from '../lib/playback.js';
import { UNDER_COLOR } from '../lib/playback.js';
import { useAsync } from '../lib/useAsync.js';
import { baseLayout, chartTheme, colorscale } from '../lib/theme.js';
import ForceTimeline from './ForceTimeline.jsx';
import Icon from './Icons.jsx';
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
const RING_R = 40;
const RING_C = 2 * Math.PI * RING_R;

function Check({ label, checked, onChange, disabled }) {
  return (
    <label className={`check ${disabled ? 'off' : ''}`}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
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
  const [modelMode, setModelMode] = useState('on'); // on | glass | off
  const [showPaths, setShowPaths] = useState(true);
  const [showAllContacts, setShowAllContacts] = useState(false);
  const [dent, setDent] = useState(true);
  const [paint, setPaint] = useState(true);
  const [showPattern, setShowPattern] = useState(true);
  const [camera, setCamera] = useState('front');
  const [zoomReq, setZoomReq] = useState({ n: 0, factor: 1 });
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(4);
  const [fullscreen, setFullscreen] = useState(false);
  const playingRef = useRef(false);
  playingRef.current = playing;
  const [finalCoverage, setFinalCoverage] = useState(null);
  const [videoOffset, setVideoOffset] = useState(session && session.video_offset_s ? session.video_offset_s : 0);
  const [videoFile, setVideoFile] = useState(session && session.video_available ? session.video_file : null);
  const videoRef = useRef(null);
  const videoOffsetRef = useRef(videoOffset);
  videoOffsetRef.current = videoOffset;
  const panelRef = useRef(null);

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
  const heroForceRef = useRef(null);
  const heroBandRef = useRef(null);
  const heroWhoRef = useRef(null);
  const ringFillRef = useRef(null);
  const timelineRef = useRef(null);
  const coverageRef = useRef(null);
  const sitesSoFarRef = useRef(null);
  const padGdRef = useRef(null);

  const duration = paths.data ? Math.max(...paths.data.map((d) => d.timestamps_s[d.timestamps_s.length - 1])) : 0;
  const offset = (paths.data && paths.data[0].model_offset_mm) || [0, 0, 0];
  const offsetKey = offset.join(',');
  const colors = fingers.map((f) => t.series[FINGER_ORDER.indexOf(f)]);
  const shares = useMemo(() => bandShares(paths.data), [paths.data]);
  /** Seconds (whole recording) with a fingertip estimated under the lifted breast. */
  const underS = useMemo(() => {
    if (!paths.data) return 0;
    const ref = paths.data[0];
    let total = 0;
    for (let i = 0; i + 1 < ref.timestamps_s.length; i += 1) {
      if (paths.data.some((d) => d.under_mound && d.under_mound[i])) total += ref.timestamps_s[i + 1] - ref.timestamps_s[i];
    }
    return total;
  }, [paths.data]);
  const siteStarts = useMemo(() => (sitesState.data ? sitesState.data.sites.map((s) => s.t_start) : []), [sitesState.data]);
  /** First moment either finger presses (>= contact force for 3 consecutive frames): the recordings start with a flat lead-in. */
  const firstPress = useMemo(() => {
    if (!paths.data) return null;
    let best = null;
    paths.data.forEach((d) => {
      for (let i = 0; i + 2 < d.force_n.length; i += 1) {
        if (d.force_n[i] >= CONTACT_FORCE_N && d.force_n[i + 1] >= CONTACT_FORCE_N && d.force_n[i + 2] >= CONTACT_FORCE_N) {
          if (best === null || d.timestamps_s[i] < best) best = d.timestamps_s[i];
          break;
        }
      }
    });
    return best;
  }, [paths.data]);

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
    let hero = { f: 0, finger: null, bands: paths.data[0].pressure_bands, under: false };
    fingers.forEach((finger, idx) => {
      const d = paths.data[idx];
      const i = frameAt(d.timestamps_s, time);
      const f = d.force_n[i];
      const el = forceRefs.current[finger];
      if (el) el.textContent = `${f.toFixed(2)} N`;
      if (f > hero.f) hero = { f, finger, bands: d.pressure_bands, under: !!(d.under_mound && d.under_mound[i]) };
    });
    if (heroForceRef.current) heroForceRef.current.textContent = hero.f.toFixed(1);
    if (heroBandRef.current) {
      const band = bandFor(hero.f, hero.bands);
      heroBandRef.current.textContent = hero.under ? `Under the breast · ${band || 'light'}` : band ? `${band[0].toUpperCase()}${band.slice(1)} pressure` : 'No contact';
      heroBandRef.current.style.background = hero.under ? UNDER_COLOR : band ? bands[band] : '';
      heroBandRef.current.style.color = hero.under ? '#fff' : band ? (band === 'light' ? '#2b1a05' : '#fff') : '';
    }
    if (heroWhoRef.current) heroWhoRef.current.textContent = hero.finger ? `${hero.finger} index pressing` : 'stronger finger';
    if (pad.data && padGdRef.current && padGdRef.current._fullLayout) {
      const k = frameAt(pad.data.timestamps_s, time);
      Plotly.restyle(padGdRef.current, { z: [padFrameGrid(pad.data, k)] }, [0]);
    }
    if (geom && geom.regionIdx.length) {
      let covered = 0;
      for (const v of geom.regionIdx) if (geom.firstContact[v] <= time) covered += 1;
      const pct = (100 * covered) / geom.regionIdx.length;
      if (coverageRef.current) coverageRef.current.textContent = pct.toFixed(0);
      if (ringFillRef.current) ringFillRef.current.style.strokeDashoffset = String(RING_C * (1 - pct / 100));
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

  useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement === panelRef.current);
    document.addEventListener('fullscreenchange', onChange);
    return () => document.removeEventListener('fullscreenchange', onChange);
  }, []);

  const seek = (value) => {
    timeRef.current = Math.min(Math.max(0, value), duration);
    render(timeRef.current);
  };
  const zoomBy = (factor) => setZoomReq((z) => ({ n: z.n + 1, factor }));
  const toggleFullscreen = () => {
    const el = panelRef.current;
    if (!el) return;
    if (document.fullscreenElement === el) document.exitFullscreen().catch(() => {});
    else if (el.requestFullscreen) el.requestFullscreen().catch(() => {});
  };
  const shareTotal = shares ? BAND_ORDER.reduce((a, b) => a + shares[b], 0) : 0;
  const bandDefs = paths.data ? paths.data[0].pressure_bands : [];
  const hasMesh = !!mesh.data;

  return (
    <StatePanel {...paths} skeletonHeight={560} unavailableText="The 3D path for this recording is not available yet." notFoundText={hasTracking === false ? 'This recording has no finger tracking.' : 'No path data for this recording.'}>
      {paths.data && (
        <section className="review">
          <div className="review-grid">
            <div className="viewer-panel" ref={panelRef}>
              <div className="viewer-stage">
                <Viewer3D
                  geom={geom}
                  paths={paths.data}
                  colors={colors}
                  navel={paths.data[0].navel_mm}
                  timeRef={timeRef}
                  showMesh={modelMode !== 'off'}
                  showPaths={showPaths}
                  dent={dent}
                  paint={paint}
                  showContacts={showAllContacts}
                  preset={camera}
                  zoomReq={zoomReq}
                  opacity={modelMode === 'glass' ? 0.3 : 1}
                  isDark={isDark}
                  sites={showPattern && sitesState.data ? sitesState.data.sites : null}
                />
                <div className="stage-overlay">
                  <div className="stage-tl">
                    <SegmentedControl options={[{ value: 'front', label: 'Front' }, { value: 'oblique', label: 'Oblique' }, { value: 'side', label: 'Side' }]} value={camera} onChange={setCamera} label="Camera" className="glass" />
                  </div>
                  <div className="stage-tr">
                    <button type="button" className="icon-btn" onClick={() => zoomBy(1.25)} aria-label="Zoom in" title="Zoom in"><Icon name="zoomIn" /></button>
                    <button type="button" className="icon-btn" onClick={() => zoomBy(0.8)} aria-label="Zoom out" title="Zoom out"><Icon name="zoomOut" /></button>
                    <button type="button" className="icon-btn" onClick={toggleFullscreen} aria-label={fullscreen ? 'Exit full screen' : 'Full screen'} title={fullscreen ? 'Exit full screen' : 'Full screen'}><Icon name={fullscreen ? 'collapse' : 'expand'} /></button>
                    <details className="menu glass">
                      <summary><Icon name="layers" /> Layers</summary>
                      <div className="menu-panel">
                        <div className="group">Show</div>
                        <Check label="Finger paths" checked={showPaths} onChange={setShowPaths} />
                        <Check label="Search pattern" checked={showPattern} onChange={setShowPattern} />
                        <Check label="Tissue dents" checked={dent} onChange={setDent} disabled={!hasMesh} />
                        <Check label="Palpated tint" checked={paint} onChange={setPaint} disabled={!hasMesh} />
                        <Check label="All contact points" checked={showAllContacts} onChange={setShowAllContacts} />
                        <div className="group">Model</div>
                        <div className="menu-row">
                          <span>Surface</span>
                          <SegmentedControl options={[{ value: 'on', label: 'Solid', disabled: !hasMesh }, { value: 'glass', label: 'Glass', disabled: !hasMesh }, { value: 'off', label: 'Off' }]} value={hasMesh ? modelMode : 'off'} onChange={setModelMode} label="Model surface" />
                        </div>
                        <div className="group">Fingers</div>
                        <div className="menu-row">
                          <span>Show</span>
                          <SegmentedControl options={[{ value: 'both', label: 'Both' }, { value: 'left', label: 'Left' }, { value: 'right', label: 'Right' }]} value={view} onChange={setView} label="Fingers" />
                        </div>
                      </div>
                    </details>
                  </div>
                  <div className="stage-bl" aria-label="Key">
                    <span className="key"><i style={{ background: t.series[0] }} /> Left index</span>
                    <span className="key"><i className="square" style={{ background: t.series[1] }} /> Right index</span>
                    <span className="sep" aria-hidden="true" />
                    <span className="key"><i className="band" style={{ background: t.palpated }} /> Palpated</span>
                    {underS > 0 && <span className="key" title="fingertip estimated beneath the lifted breast (geometric estimate)"><i className="band" style={{ background: UNDER_COLOR }} /> Under the breast</span>}
                    {BAND_ORDER.map((b) => (
                      <span className="key" key={b}><i className="band" style={{ background: bands[b] }} /> {b[0].toUpperCase()}{b.slice(1)} pressure</span>
                    ))}
                  </div>
                </div>
              </div>

              <div className="viewer-foot">
                <div className="transport">
                  <button type="button" className="play-btn" onClick={() => setPlaying((p) => !p)} aria-label={playing ? 'Pause' : 'Play'}>
                    <Icon name={playing ? 'pause' : 'play'} />
                  </button>
                  <button type="button" className="icon-btn" onClick={() => { setPlaying(false); seek(0); }} aria-label="Restart" title="Restart"><Icon name="restart" /></button>
                  {firstPress !== null && firstPress > 1 && (
                    <button type="button" className="icon-btn" onClick={() => seek(firstPress)} aria-label="Skip to the first press" title={`Skip the flat lead-in: first press at ${formatDuration(firstPress)}`}><Icon name="hand" /></button>
                  )}
                  <SegmentedControl options={SPEEDS} value={speed} onChange={setSpeed} label="Playback speed" />
                  <input ref={scrubRef} className="scrub" type="range" min="0" max={duration} step="0.05" defaultValue="0" aria-label="Playback position" onInput={(e) => seek(Number(e.target.value))} />
                  <span className="clock tabular"><b ref={clockRef}>0:00</b> / {formatDuration(duration)}</span>
                </div>
                <div className="timeline-row">
                  <ForceTimeline ref={timelineRef} series={paths.data} duration={duration} colors={colors} isDark={isDark} bands={bandDefs} onSeek={(v) => { setPlaying(false); seek(v); }} />
                  <div className="timeline-legend" aria-hidden="true">
                    {fingers.map((f, i) => (
                      <span key={f}><i style={{ background: colors[i] }} />{f} index</span>
                    ))}
                    {[...BAND_ORDER].reverse().map((b) => (
                      <span key={b}><i className="band" style={{ background: bands[b] }} />{b}</span>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            <aside className="scorecard" aria-label="Live scorecard">
              <div className="sc-head">
                <h3>Live metrics</h3>
                <span className="hint">{formatDuration(duration)} recording</span>
              </div>
              <div className="sc-hero">
                <div className="sc-force">
                  <div className="n"><span ref={heroForceRef}>0.0</span><span className="u">N</span></div>
                  <div className="k" ref={heroWhoRef}>stronger finger</div>
                  <em ref={heroBandRef} className="band-chip">No contact</em>
                </div>
                <div className="ring" title="Share of the breast-mound surface within 12 mm of a press so far (geometric estimate)">
                  <svg viewBox="0 0 92 92" width="92" height="92" aria-hidden="true">
                    <circle className="track" cx="46" cy="46" r={RING_R} />
                    <circle ref={ringFillRef} className="fill" cx="46" cy="46" r={RING_R} strokeDasharray={RING_C} strokeDashoffset={RING_C} />
                  </svg>
                  <span className="val"><span ref={coverageRef}>0</span><span className="u">%</span></span>
                  <span className="k">area palpated{finalCoverage !== null ? ` · ends ${finalCoverage.toFixed(0)}%` : ''}</span>
                </div>
              </div>
              <div className="sc-fingers" aria-label="Force per finger">
                {fingers.map((f) => (
                  <span key={f}><i className={f === 'right' ? 'square' : ''} style={{ background: t.series[FINGER_ORDER.indexOf(f)] }} />{f} <b className="tabular" ref={(el) => { forceRefs.current[f] = el; }}>0.00 N</b></span>
                ))}
              </div>
              <div className="sc-row">
                <span className="k">palpation sites found</span>
                <span className="n"><span ref={sitesSoFarRef}>0</span><span className="u">{sitesState.data ? `/ ${sitesState.data.n_sites}` : ''}</span></span>
              </div>
              {underS > 0 && (
                <div className="sc-row" title="Geometric estimate: fingertip inside the mound footprint, at chest-wall height, on the inferior side. Check against the video.">
                  <span className="k">under the breast</span>
                  <span className="n"><span style={{ color: UNDER_COLOR }}>{formatDuration(underS)}</span><span className="u">min · estimate</span></span>
                </div>
              )}
              {shares && shareTotal > 0 && (
                <div className="sc-block">
                  <h3>Pressure distribution <span className="hint">share of contact time</span></h3>
                  <div className="share-bar" role="img" aria-label="Share of contact time per pressure band">
                    {BAND_ORDER.map((b) => (
                      <i key={b} style={{ width: `${(100 * shares[b]) / shareTotal}%`, background: bands[b] }} />
                    ))}
                  </div>
                  <div className="share-legend">
                    {BAND_ORDER.map((b) => {
                      const def = bandDefs.find((x) => x.band === b);
                      return (
                        <span key={b} title={def ? `${def.high == null ? `≥${def.low}` : `${def.low}–${def.high}`} N` : undefined}><i style={{ background: bands[b] }} />{b} <b>{Math.round((100 * shares[b]) / shareTotal)}%</b></span>
                      );
                    })}
                  </div>
                </div>
              )}
              <div className="sc-media">
                <VideoTile sessionId={sessionId} videoRef={videoRef} videoFile={videoFile} onVideoFile={setVideoFile} offset={videoOffset} onOffset={setVideoOffset} firstPress={firstPress} onSeek={(v) => { setPlaying(false); seek(v); }} />
                {hasPad !== false && (
                  <div className="sc-tile">
                    <h3>Pad {pad.data ? <span className="hint">live</span> : null}</h3>
                    {pad.data ? (
                      <Plot
                        data={[{ z: padFrameGrid(pad.data, 0), type: 'heatmap', colorscale: colorscale(t.ramp), zmin: 0, zmax: pad.data.vmax, zsmooth: 'best', showscale: false, hoverinfo: 'skip' }]}
                        onInitialized={(_, gd) => { padGdRef.current = gd; }}
                        onPurge={() => { padGdRef.current = null; }}
                        layout={baseLayout(isDark, { height: 200, margin: { l: 0, r: 0, t: 0, b: 0 }, xaxis: { visible: false, constrain: 'domain' }, yaxis: { visible: false, autorange: 'reversed', scaleanchor: 'x', scaleratio: 1, constrain: 'domain' } })}
                        config={{ displayModeBar: false, responsive: true, scrollZoom: false, staticPlot: true }}
                        useResizeHandler
                        style={{ width: '100%', height: 200 }}
                      />
                    ) : (
                      <div className="sc-empty">{hasPad === false ? 'No pad in this recording' : 'Pad frames not available'}</div>
                    )}
                  </div>
                )}
              </div>
            </aside>
          </div>
          {mesh.data === null && <p className="hint">Breast model not loaded on this backend (run scripts/make_mesh.py); showing paths only.</p>}
        </section>
      )}
    </StatePanel>
  );
}


function clipLabel(v) {
  const when = v.created ? new Date(v.created).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
  const dur = v.duration_s ? `${Math.floor(v.duration_s / 60)}:${String(Math.round(v.duration_s % 60)).padStart(2, '0')}` : '';
  return [v.file, when, dur].filter(Boolean).join(' · ');
}

/**
 * Video tile of the scorecard: the clip mapped to the session, a picker over
 * every clip under data/videos (the lab's phone videos were not synchronised
 * with the sensors, so the mapping and the offset are set by eye and saved to
 * metadata.csv through PUT /sessions/{id}/video).
 */
function VideoTile({ sessionId, videoRef, videoFile, onVideoFile, offset, onOffset, firstPress, onSeek }) {
  const clips = useAsync(() => listVideos().catch(() => ({ videos: [] })), [sessionId]);
  const [saveState, setSaveState] = useState('');
  const lastSaved = useRef(offset);
  const list = clips.data ? clips.data.videos : [];

  const save = async (file, off) => {
    setSaveState('saving');
    try {
      await assignVideo(sessionId, file, off);
      setSaveState('saved');
      clips.retry();
    } catch (err) {
      setSaveState(err.status === 501 ? 'not available in fake mode' : `not saved: ${err.message}`);
    }
  };

  // offset edits are saved after a short pause (only when the value really changed)
  useEffect(() => {
    if (!videoFile || offset === lastSaved.current) return undefined;
    const id = setTimeout(() => {
      lastSaved.current = offset;
      save(videoFile, offset);
    }, 700);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offset]);

  const choose = (file) => {
    onVideoFile(file || null);
    save(file || null, offset);
  };

  return (
    <div className="sc-tile">
      <h3>
        Video {videoFile ? <span className="hint">{saveState || 'synced'}</span> : <span className="hint">{saveState}</span>}
      </h3>
      {videoFile ? (
        <>
          <video key={videoFile} ref={videoRef} className="sc-video-el" src={`${videoUrl(sessionId)}?v=${encodeURIComponent(videoFile)}`} crossOrigin="use-credentials" muted playsInline preload="metadata" controls />
          <label className="sc-offset" title="Seconds added to the session clock to find the matching video frame.">
            <span>offset</span>
            <input type="number" step="0.5" value={offset} onChange={(e) => onOffset(Number(e.target.value) || 0)} aria-label="video offset in seconds" />
            <span>s</span>
            {firstPress !== null && (
              <button
                type="button"
                className="btn small"
                title={`Pause the player, scrub the video to the moment the examiner first presses, then click: the offset is set so that frame matches the first press in the data (${formatDuration(firstPress)}).`}
                onClick={() => {
                  const vid = videoRef.current;
                  if (!vid) return;
                  onOffset(Math.round((vid.currentTime - firstPress) * 2) / 2);
                  onSeek(firstPress);
                }}
              >
                Align first press
              </button>
            )}
          </label>
        </>
      ) : (
        <div className="sc-empty">{list.length ? 'No video mapped yet: pick a clip below' : 'No video mapped for this session'}</div>
      )}
      {list.length > 0 && (
        <select className="sc-clip" value={videoFile || ''} onChange={(e) => choose(e.target.value)} aria-label="Clip for this session">
          <option value="">— no video —</option>
          {list.map((v) => (
            <option key={v.file} value={v.file}>
              {clipLabel(v)}
              {v.sessions.length && !(v.sessions.length === 1 && v.sessions[0] === sessionId) ? ` (${v.sessions.join(', ')})` : ''}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}
