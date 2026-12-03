import { fmtStamp } from '../lib/format';

/**
 * How long a leader decision has waited (1.40): working days, with a bar that fills towards twice the TMO
 * escalation days and turns red once escalated.
 */
export default function Waiting({ days, since, limit, escalated }: { days: number; since: string | null | undefined; limit: number; escalated: boolean }) {
  const share = Math.min(1, days / Math.max(1, limit * 2));
  return (
    <div className={`apv-wait${escalated ? ' late' : ''}`} data-tip={since ? `Waiting since ${fmtStamp(since)}${escalated ? ` · escalated after ${limit} working days` : ''}` : 'Not waiting yet'}>
      <b>{days}</b><span>{days === 1 ? 'working day' : 'working days'}</span>
      <i style={{ ['--w' as string]: `${Math.max(4, share * 100)}%` }} />
    </div>
  );
}
