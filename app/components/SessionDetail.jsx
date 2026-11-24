import { getSession } from '../lib/api.js';
import { formatDate, formatDuration } from '../lib/format.js';
import { useAsync } from '../lib/useAsync.js';
import FingerPathPlot from './FingerPathPlot.jsx';
import HeatmapPlot from './HeatmapPlot.jsx';
import Icon from './Icons.jsx';
import Path3DPlot from './Path3DPlot.jsx';
import PressurePlot from './PressurePlot.jsx';
import ReportCard from './ReportCard.jsx';
import StatePanel from './StatePanel.jsx';

function Chip({ icon, label, value, on }) {
  return (
    <span className={`mchip ${on ? 'on' : ''}`} title={label}>
      <Icon name={icon} />
      {value}
    </span>
  );
}

/**
 * Session page: header with the recording's facts, the player with its live
 * scorecard as the hero, then the report and the detail charts.
 */
export default function SessionDetail({ sessionId, sessions = [], isDark, health, onBack, onSwitch }) {
  const state = useAsync(() => getSession(sessionId), [sessionId]);
  const s = state.data;
  const live = health && health.status === 'ok' ? (health.data.fake_data ? 'Fake data' : 'Live data') : health && health.status === 'error' ? 'Backend offline' : 'Connecting';
  const liveCls = health && health.status === 'ok' ? '' : health && health.status === 'error' ? 'down' : 'wait';

  return (
    <>
      <div className="page-head">
        <div className="title">
          <div className="crumbs">
            <button type="button" onClick={onBack}>
              Sessions
            </button>
            <span>/</span>
            <span>Session review</span>
          </div>
          <div className="title-row">
            <h1>{sessionId}</h1>
            {s && (
              <div className="meta-chips">
                <Chip icon="user" label="participant" value={s.participant.id} />
                <Chip icon="badge" label="experience level" value={s.participant.experience_level} />
                {s.date ? <Chip icon="calendar" label="date" value={formatDate(s.date)} /> : null}
                <Chip icon="timer" label="duration" value={formatDuration(s.duration_s)} />
                <Chip icon="pad" label="pressure pad" value={s.has_pressure_pad ? 'pressure pad' : 'no pad'} on={s.has_pressure_pad} />
              </div>
            )}
          </div>
        </div>
        <div className="actions">
          <span className={`live-pill ${liveCls}`}>{live}</span>
          {sessions.length > 1 && (
            <select className="session-jump" value={sessionId} onChange={(e) => onSwitch(e.target.value)} aria-label="Switch session">
              {sessions.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.id} · {x.participant.id}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      <StatePanel {...state} skeletonHeight={560}>
        {s && <Path3DPlot sessionId={sessionId} session={s} isDark={isDark} hasTracking={s.has_finger_tracking} hasPad={s.has_pressure_pad} />}
      </StatePanel>

      <div className="details-head">
        <h2>Session summary</h2>
        {s && s.notes ? <span className="hint">{s.notes}</span> : null}
      </div>
      <ReportCard sessionId={sessionId} />

      <div className="details-head">
        <h2>Spatial</h2>
      </div>
      <div className="section-grid">
        <FingerPathPlot sessionId={sessionId} isDark={isDark} hasTracking={s ? s.has_finger_tracking : undefined} />
        <HeatmapPlot sessionId={sessionId} isDark={isDark} hasPad={s ? s.has_pressure_pad : undefined} />
      </div>

      <div className="details-head">
        <h2>Signals</h2>
      </div>
      <PressurePlot key={`${sessionId}-${s ? s.has_pressure_pad : 'x'}`} sessionId={sessionId} isDark={isDark} hasPad={s ? s.has_pressure_pad : undefined} />
    </>
  );
}
