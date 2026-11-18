import { getSession } from '../api.js';
import { formatDate, formatDuration, formatNumber } from '../lib/format.js';
import { useAsync } from '../lib/useAsync.js';
import FingerPathPlot from './FingerPathPlot.jsx';
import Path3DPlot from './Path3DPlot.jsx';
import HeatmapPlot from './HeatmapPlot.jsx';
import PressurePlot from './PressurePlot.jsx';
import ReportCard from './ReportCard.jsx';
import StatePanel from './StatePanel.jsx';

function Fact({ k, v }) {
  return (
    <div className="fact">
      <span className="k">{k}</span>
      <span className="v tabular">{v}</span>
    </div>
  );
}

export default function SessionDetail({ sessionId, isDark }) {
  const state = useAsync(() => getSession(sessionId), [sessionId]);
  const s = state.data;

  return (
    <>
      <section className="card">
        <StatePanel {...state} skeletonHeight={64}>
          {s && (
            <div className="session-head">
              <div className="title">
                <h2>{s.id}</h2>
                <span className="sub">
                  {s.participant.id} · {s.participant.role} · {s.participant.experience_level}
                  {s.notes ? ` · ${s.notes}` : ''}
                </span>
              </div>
              <div className="facts">
                <Fact k="Date" v={formatDate(s.date)} />
                <Fact k="Duration" v={formatDuration(s.duration_s)} />
                <Fact k="Sample rate" v={`${formatNumber(s.sample_rate_hz, 1)} Hz`} />
                <Fact k="Frames" v={s.n_frames.toLocaleString('en-GB')} />
                <Fact k="Pad sensors" v={s.has_pressure_pad ? s.n_sensors.toLocaleString('en-GB') : 'none'} />
                <Fact k="Finger tracking" v={s.has_finger_tracking ? 'yes' : 'no'} />
              </div>
            </div>
          )}
        </StatePanel>
      </section>

      <section className="card">
        <div className="card-head">
          <h2>
            Summary report <span className="hint">per-session features</span>
          </h2>
        </div>
        <ReportCard sessionId={sessionId} />
      </section>

      <div className="grid-2">
        <PressurePlot key={`${sessionId}-${s ? s.has_pressure_pad : 'x'}`} sessionId={sessionId} isDark={isDark} hasPad={s ? s.has_pressure_pad : undefined} />
        <HeatmapPlot sessionId={sessionId} isDark={isDark} hasPad={s ? s.has_pressure_pad : undefined} />
      </div>

      <FingerPathPlot sessionId={sessionId} isDark={isDark} hasTracking={s ? s.has_finger_tracking : undefined} />

      <Path3DPlot sessionId={sessionId} isDark={isDark} hasTracking={s ? s.has_finger_tracking : undefined} hasPad={s ? s.has_pressure_pad : undefined} />
    </>
  );
}
