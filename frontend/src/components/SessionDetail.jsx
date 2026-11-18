import { getSession } from '../api.js';
import { useAsync } from '../lib/useAsync.js';
import FingerPathPlot from './FingerPathPlot.jsx';
import HeatmapPlot from './HeatmapPlot.jsx';
import Path3DPlot from './Path3DPlot.jsx';
import PressurePlot from './PressurePlot.jsx';
import ReportCard from './ReportCard.jsx';
import StatePanel from './StatePanel.jsx';

/**
 * Session page: the player with its live scorecard is the hero; the report
 * and the detail charts sit below the fold.
 */
export default function SessionDetail({ sessionId, isDark }) {
  const state = useAsync(() => getSession(sessionId), [sessionId]);
  const s = state.data;

  return (
    <>
      <StatePanel {...state} skeletonHeight={560}>
        {s && <Path3DPlot sessionId={sessionId} session={s} isDark={isDark} hasTracking={s.has_finger_tracking} hasPad={s.has_pressure_pad} />}
      </StatePanel>

      <div className="details-head">
        <h2>Summary report</h2>
        {s && s.notes ? <span className="hint">{s.notes}</span> : null}
      </div>
      <section className="card">
        <ReportCard sessionId={sessionId} />
      </section>

      <div className="details-head">
        <h2>Signals</h2>
      </div>
      <div className="grid-2">
        <PressurePlot key={`${sessionId}-${s ? s.has_pressure_pad : 'x'}`} sessionId={sessionId} isDark={isDark} hasPad={s ? s.has_pressure_pad : undefined} />
        <HeatmapPlot sessionId={sessionId} isDark={isDark} hasPad={s ? s.has_pressure_pad : undefined} />
      </div>
      <FingerPathPlot sessionId={sessionId} isDark={isDark} hasTracking={s ? s.has_finger_tracking : undefined} />
    </>
  );
}
