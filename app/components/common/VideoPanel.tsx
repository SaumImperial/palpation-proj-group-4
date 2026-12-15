import { useEffect, useMemo, useRef, useState } from "react";
import { api, Exam, VideoFile, VideoInfo } from "../../lib/api";
import { clockText } from "../../lib/format";
import { Clock, useClock } from "../../lib/playback";
import { firstPress } from "../../lib/timeline";
import type { Dataset } from "../../lib/api";

const RESYNC_S = 0.35;     // re-seek the video if it drifts further than this from playback

/**
 * The examination's video (a clip in data/videos/), following the playback clock.
 * Video time = time in the original recording + offset; the offset comes from data/videos.csv and
 * can be nudged here, or set from the first press (from Carla's prototype): stop following playback,
 * find the frame where the examiner first presses, and the offset is worked out so that frame
 * matches the first press in the data. Save writes the offset back to videos.csv. An examination
 * without a video (or with the wrong one) gets its clip chosen here, from the files in the folder.
 */
type VideoProps = { exam: Exam | null; clock: Clock; dataset: Dataset };

export default function VideoPanel(props: VideoProps) {
  // Two folders may contain the same ID and filename but entirely different recordings.
  return <SessionVideo key={JSON.stringify([props.dataset.folder, props.exam?.id])} {...props} />;
}

function SessionVideo({ exam, clock, dataset }: VideoProps) {
  const { position, playing } = useClock(clock);
  const video = useRef<HTMLVideoElement>(null);
  const [info, setInfo] = useState<VideoInfo | null>(null);
  const [offset, setOffset] = useState(0);
  const [failed, setFailed] = useState(false);
  const [aligning, setAligning] = useState(false);
  const [files, setFiles] = useState<{ folder: string; files: VideoFile[] } | null>(null);
  const [picking, setPicking] = useState(false);
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const first = useMemo(() => (exam ? firstPress(exam.samples, dataset.settings.contactForce) : null), [exam, dataset]);

  useEffect(() => {
    let current = true;
    setInfo(null); setFiles(null); setFailed(false); setAligning(false); setPicking(false); setChoice(""); setProblem("");
    if (exam) api.videoInfo(exam.id)
      .then((v) => { if (current) { setInfo(v); setOffset(v.offset); } })
      .catch((e: Error) => { if (current) setProblem(e.message); });
    return () => { current = false; };
  }, [exam?.id, dataset]);  // eslint-disable-line react-hooks/exhaustive-deps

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
  const openPicker = () => {
    setPicking(true); setProblem("");
    if (!files) api.videos().then(setFiles).catch((e: Error) => { setFiles({ folder: "", files: [] }); setProblem(e.message); });
  };
  /** Write the clip (null = keep it) and the offset to data/videos.csv, then show what was saved. */
  const save = async (file: string | null) => {
    if (!exam) return;
    setBusy(true); setProblem("");
    try {
      const v = await api.saveVideo(exam.id, file, file && file !== info?.file ? 0 : offset);
      setInfo(v); setOffset(v.offset); setFailed(false); setPicking(false); setChoice(""); setFiles(null);
    } catch (e) {
      setProblem((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const dirty = !!info?.available && Math.abs(offset - info.offset) > 1e-9;

  const skip = first !== null && first > 1 && (
    <button className="small" title={`Skip the flat lead-in: the first press is at ${clockText(first)}`}
      onClick={() => clock.seek(first)}>Skip to first press</button>
  );
  const picker = picking && (
    <div className="offset align">
      <select value={choice} onChange={(e) => setChoice(e.target.value)} disabled={!files?.files.length}>
        <option value="">{!files ? "Looking in the videos folder…" : files.files.length ? "Choose a clip…" : "No clips in the videos folder"}</option>
        {files?.files.map((f) => (
          <option key={f.file} value={f.file}>{f.file} · {f.sizeMb} MB{f.usedBy.length ? ` · used by ${f.usedBy.join(", ")}` : ""}</option>
        ))}
      </select>
      <button className="primary small" disabled={!choice || busy} onClick={() => save(choice)}>Use this clip</button>
      <button className="small" onClick={() => setPicking(false)}>Cancel</button>
      <span className="hint" title={files?.folder || ""}>The clips in the videos folder. The choice goes into videos.csv; then line it up on the first press.</span>
    </div>
  );
  const note = problem && <p className="hint warn">{problem}</p>;
  if (!exam) return null;
  if (!info) return <div className="video-panel empty"><h4>Video</h4>{note || <p className="hint">Checking for video…</p>}</div>;
  if (!info?.available || failed) {
    return (
      <div className="video-panel empty">
        <h4>Video<span className="grow" />{skip}</h4>
        <p className="hint">{failed ? "The video could not be played. Check that it is downloaded locally."
          : info?.file ? `Check videos/${info.file} in the extracted data folder.`
          : "No clip linked to this examination. If you expected one, check that videos.csv is beside the videos folder."}</p>
        {!picking && <button className="small" onClick={openPicker}>Choose a clip…</button>}
        {picker}
        {note}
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
        <video key={info.file} ref={video} src={api.videoUrl(exam.id)} muted playsInline preload="auto" crossOrigin="use-credentials" controls={aligning}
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
              title={`Line the video up yourself: find the frame of the first press (at ${clockText(first)} in the data), then Save.`}>
              Align on first press…
            </button>
          )}
          <button className="primary small" disabled={!dirty || busy} onClick={() => save(null)}
            title={dirty ? "Write this offset to data/videos.csv" : "The offset is as saved in data/videos.csv"}>Save</button>
          {!picking && <button className="small" title={`Now ${info.file}. Choose another file from the videos folder.`} onClick={openPicker}>Change clip…</button>}
        </div>
      )}
      {picker}
      {note}
    </div>
  );
}
