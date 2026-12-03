import type { Priority } from '../api/types';
import { PRIORITIES } from '../lib/fields';

/** A task's priority as a small coloured label (Critical, High, Medium, Low). */
export default function PriorityPill({ priority, compact = false }: { priority?: Priority | null; compact?: boolean }) {
  const p = PRIORITIES.find((x) => x.id === priority);
  if (!p) return null;
  return (
    <span className={`prio prio-${p.id}${compact ? ' sm' : ''}`} style={{ ['--c' as string]: p.tone }} data-tip={compact ? `Priority: ${p.label}` : undefined}>
      {p.label}
    </span>
  );
}
