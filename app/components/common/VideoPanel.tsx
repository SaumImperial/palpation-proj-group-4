import { useEffect, useRef, useState } from "react";
import { api, Exam, VideoInfo } from "../../lib/api";
import { Clock, useClock } from "../../lib/playback";
import Est, { estimatesByKey } from "./Estimate";
import type { Dataset } from "../../lib/api";

const RESYNC_S = 0.35;     // re-seek the video if it drifts further than this from playback

/**
 * The examination's video (data/videos/<ID>.mp4), following the playback clock.
 * Video time = time in the original recording + offset; the offset comes from data/videos.csv and
 * can be nudged here (not saved) if the lab's estimate looks off.
 */
export default function VideoPanel({ exam, clock, dataset }: { exam: Exam | null; clock: Clock; dataset: Dataset }) {
  const { position, playing } = useClock(clock);
  const video = useRef<HTMLVideoElement>(null);
  const [info, setInfo] = useState<VideoInfo | null>(null);
  const [offset, setOffset] = useState(0);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true;
    setInfo(null); setFailed(false);
    if (exam) api.videoInfo(exam.id).then((v) => { if (current) { setInfo(v); setOffset(v.offset); } }).catch(() => {});
    return () => { current = false; };
  }, [exam?.id]);  // eslint-disable-line react-hooks/exhaustive-deps

  // follow the clock: seek when it drifts, play and pause with it, at its speed
  useEffect(() => {
    const v = video.current;
    if (!v || !exam || v.readyState < 1) return;
    const target = position + exam.timeShift + offset;
    if (target < 0 || target > (v.duration || Infinity)) {
      if (!v.paused) v.pause();
      return;
    }
    if (Math.abs(v.currentTime - target) > RESYNC_S) v.currentTime = target;
    v.playbackRate = Math.min(16, Math.max(0.25, clock.speed));
    if (playing && v.paused) v.play().catch(() => {});
    if (!playing && !v.paused) v.pause();
  }, [position, playing, offset, exam, clock]);

  if (!exam) return null;
  if (!info?.available || failed) {
    return (
      <div className="video-panel empty">
        <h4>Video</h4>
        <p className="hint">{failed ? "The video could not be played." : "No video for this examination."}</p>
      </div>
    );
  }
  const outside = position + exam.timeShift + offset < 0;
  return (
    <div className="video-panel">
      <h4>
        Video <Est estimates={estimatesByKey(dataset, ["video_sync"])} />
        <span className="grow" />
        <button className="icon" title="Full screen" onClick={() => video.current?.requestFullscreen?.()}>⤢</button>
      </h4>
      <div className="video-box">
        <video ref={video} src={api.videoUrl(exam.id)} muted playsInline preload="auto" crossOrigin="use-credentials"
          onLoadedMetadata={() => clock.seek(clock.position)} onError={() => setFailed(true)} />
        {outside && <span className="video-note">Video starts at {(-(exam.timeShift + offset)).toFixed(0)} s</span>}
      </div>
      <label className="hint offset" title="Seconds added to the recording time to get the video time (from data/videos.csv)">
        Offset <input type="number" step={0.5} value={offset} onChange={(e) => setOffset(Number(e.target.value) || 0)} /> s
      </label>
    </div>
  );
}
