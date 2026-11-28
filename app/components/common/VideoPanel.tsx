import { useEffect, useMemo, useRef, useState } from "react";
import { api, Exam, VideoInfo } from "../../lib/api";
import { clockText } from "../../lib/format";
import { Clock, useClock } from "../../lib/playback";
import { firstPress } from "../../lib/timeline";
import type { Dataset } from "../../lib/api";

const RESYNC_S = 0.35;     // re-seek the video if it drifts further than this from playback

/**
 * The examination's video (data/videos/<ID>.mp4), following the playback clock.
 * Video time = time in the original recording + offset; the offset comes from data/videos.csv and
 * can be nudged here (not saved) if the lab's estimate looks off, or set from the first press (from
 * Carla's prototype): stop following playback, find the frame where the examiner first presses, and
 * the offset is worked out so that frame matches the first press in the data.
 */
export default function VideoPanel({ exam, clock, dataset }: { exam: Exam | null; clock: Clock; dataset: Dataset }) {
  const { position, playing } = useClock(clock);
  const video = useRef<HTMLVideoElement>(null);
  const [info, setInfo] = useState<VideoInfo | null>(null);
  const [offset, setOffset] = useState(0);
  const [failed, setFailed] = useState(false);
  const [aligning, setAligning] = useState(false);
  const first = useMemo(() => (exam ? firstPress(exam.samples, dataset.settings.contactForce) : null), [exam, dataset]);

  useEffect(() => {
    let current = true;
    setInfo(null); setFailed(false); setAligning(false);
    if (exam) api.videoInfo(exam.id).then((v) => { if (current) { setInfo(v); setOffset(v.offset); } }).catch(() => {});
    return () => { current = false; };
  }, [exam?.id]);  // eslint-disable-line react-hooks/exhaustive-deps

  // follow the clock: seek when it drifts, play and pause with it, at its speed
  useEffect(() => {
    const v = video.current;
    if (!v || !exam || v.readyState < 1 || aligning) return;
    const target = position + exam.timeShift + offset;
    if (target < 0 || target > (v.duration || Infinity)) {
      if (!v.paused) v.pause();
      return;
    }
    if (Math.abs(v.currentTime - target) > RESYNC_S) v.currentTime = target;
    v.playbackRate = Math.min(16, Math.max(0.25, clock.speed));
    if (playing && v.paused) v.play().catch(() => {});
    if (!playing && !v.paused) v.pause();
  }, [position, playing, offset, exam, clock, aligning]);

  const startAligning = () => {
    clock.pause();
    video.current?.pause();
    setAligning(true);
  };
  /** The video is showing the first press: set the offset so this frame matches it in the data. */
  const alignHere = () => {
    const v = video.current;
    if (!v || !exam || first === null) return;
    setOffset(Math.round((v.currentTime - first - exam.timeShift) * 10) / 10);
    setAligning(false);
    clock.seek(first);
  };
  const skip = first !== null && first > 1 && (
    <button className="small" title={`Skip the flat lead-in: the first press is at ${clockText(first)}`}
      onClick={() => clock.seek(first)}>Skip to first press</button>
  );
  if (!exam) return null;
  if (!info?.available || failed) {
    return (
      <div className="video-panel empty">
        <h4>Video<span className="grow" />{skip}</h4>
        <p className="hint">{failed ? "The video could not be played." : "No video for this examination."}</p>
      </div>
    );
  }
  const outside = position + exam.timeShift + offset < 0;
  return (
    <div className="video-panel">
      <h4>
        Video
        <span className="grow" />
        {skip}
        <button className="icon" title="Full screen" onClick={() => video.current?.requestFullscreen?.()}>⤢</button>
      </h4>
      <div className="video-box">
        <video ref={video} src={api.videoUrl(exam.id)} muted playsInline preload="auto" crossOrigin="use-credentials" controls={aligning}
          onLoadedMetadata={() => clock.seek(clock.position)} onError={() => setFailed(true)} />
        {outside && !aligning && <span className="video-note">Video starts at {(-(exam.timeShift + offset)).toFixed(0)} s</span>}
      </div>
      {aligning ? (
        <div className="offset align">
          <span className="hint">Play or scrub the video to the moment the examiner first presses, then:</span>
          <button className="primary small" onClick={alignHere}>This is the first press</button>
          <button className="small" onClick={() => setAligning(false)}>Cancel</button>
        </div>
      ) : (
        <div className="offset">
          <label className="hint" title="Seconds added to the recording time to get the video time (from data/videos.csv)">
            Offset <input type="number" step={0.5} value={offset} onChange={(e) => setOffset(Number(e.target.value) || 0)} /> s
          </label>
          {first !== null && (
            <button className="small" onClick={startAligning}
              title={`Line the video up yourself: find the frame of the first press (at ${clockText(first)} in the data). Not saved.`}>
              Align on first press…
            </button>
          )}
        </div>
      )}
    </div>
  );
}
