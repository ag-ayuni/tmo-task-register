/**
 * Planned against actual progress (1.49), the same rules as the server (apps/register/progress.py):
 * planned % by today = the share of the planned working days already past; gap = actual − planned
 * (points). Green: on track or ahead (at most 5 points behind); amber: 5 to 15 points behind; red: more.
 */
import { todayIso, workingDays } from './format';

export type Schedule = '' | 'green' | 'amber' | 'red';
export const AMBER_GAP = 5;
export const RED_GAP = 15;

export const SCHEDULE: Record<Exclude<Schedule, ''>, { label: string; tone: string; soft: string }> = {
  green: { label: 'On track', tone: 'var(--ok)', soft: 'var(--ok-soft)' },
  amber: { label: 'Slightly behind', tone: 'var(--warn)', soft: 'var(--warn-soft)' },
  red: { label: 'Behind plan', tone: 'var(--bad)', soft: 'var(--bad-soft)' },
};

export function plannedPercentOf(start: string | null | undefined, finish: string | null | undefined, today = todayIso()): number | null {
  if (!start || !finish || finish < start) return null;
  if (today < start) return 0;
  if (today >= finish) return 100;
  const total = workingDays(start, finish) || 1;
  const done = workingDays(start, today) || 0;
  return Math.max(0, Math.min(100, Math.round((100 * done) / total)));
}

export function scheduleOf(actual: number, planned: number | null, finished: boolean): Schedule {
  if (planned === null) return '';
  if (finished) return 'green';
  const gap = actual - planned;
  if (gap >= -AMBER_GAP) return 'green';
  return gap >= -RED_GAP ? 'amber' : 'red';
}

/** Planned vs actual: two bars, the gap in points, coloured by schedule. */
export const gapText = (gap: number | null) => (gap === null ? '—' : gap === 0 ? 'on plan' : `${gap > 0 ? '+' : '−'}${Math.abs(gap)} pts`);
