import { SCHEDULE, gapText, type Schedule } from '../lib/schedule';

/**
 * Planned against actual progress (1.49): the planned % by today and the actual %, as two bars, and the
 * gap in points, coloured green (on track), amber (slightly behind) or red (behind plan).
 */
export default function PlanVsActual({ actual, planned, schedule, compact }: { actual: number; planned: number | null; schedule: Schedule; compact?: boolean }) {
  if (planned === null) return <span className="t2 small">No planned dates</span>;
  const s = schedule ? SCHEDULE[schedule] : null;
  const gap = actual - planned;
  return (
    <div className={`pva${compact ? ' compact' : ''}`} style={s ? { ['--rag' as string]: s.tone, ['--rag-soft' as string]: s.soft } : undefined}
      aria-label={`Planned ${planned}% by today, actual ${actual}%: ${s?.label ?? ''} (${gapText(gap)})`}>
      <div className="pva-bars" aria-hidden="true">
        <span className="pva-row"><em>Plan</em><span className="pva-bar plan"><i style={{ width: `${planned}%` }} /></span><b>{`${planned}%`}</b></span>
        <span className="pva-row"><em>Actual</em><span className="pva-bar act"><i style={{ width: `${actual}%` }} /></span><b>{`${actual}%`}</b></span>
      </div>
      {s && <span className={`pva-chip rag-${schedule}`} data-tip={`${s.label}: actual ${actual}% against ${planned}% planned by today`}>{gap >= 0 ? (gap === 0 ? 'On plan' : gapText(gap)) : gapText(gap)}</span>}
    </div>
  );
}
