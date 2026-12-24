import type { WorkItem } from '../api/types';
import { PRIORITIES } from './fields';
import { addDays, fmtDate, isoDate, monthLabel, monthsBetween, parseDate } from './format';

/** The Work Map: a group's tasks and the requests of other groups, and what runs at the same time. */

const RANK = { critical: 0, high: 1, medium: 2, low: 3 } as const;
/** The most important first, then the earliest. */
export const byPriority = (a: WorkItem, b: WorkItem) =>
  RANK[a.priority] - RANK[b.priority] || (a.start ?? '9').localeCompare(b.start ?? '9') || a.code.localeCompare(b.code);

/** Work of its own: a request carried by one of our tasks shows there, and a rejected one is not to be done. */
export const isWork = (i: WorkItem) => !i.covered_by && i.stage !== 'declined';
export const datesText = (i: WorkItem) => (i.start && i.finish ? `${fmtDate(i.start)} → ${fmtDate(i.finish)}` : 'No dates yet');

/** The other work that runs in the dates of an item. */
export function besides(i: WorkItem, all: WorkItem[]): WorkItem[] {
  if (!i.start || !i.finish) return [];
  return all.filter((x) => x.key !== i.key && x.id !== i.covered_by?.id && isWork(x) && !!x.start && !!x.finish
    && x.start <= i.finish! && x.finish >= i.start!).sort(byPriority);
}

/** "1 critical, 2 high": the important part of a list. */
export const important = (rows: WorkItem[]) =>
  PRIORITIES.filter((p) => p.id === 'critical' || p.id === 'high')
    .map((p) => ({ n: rows.filter((r) => r.priority === p.id).length, label: p.label.toLowerCase() }))
    .filter((p) => p.n).map((p) => `${p.n} ${p.label}`).join(', ');

/** The dates an item spans with some room around it, the place of a day on it (0 to 100), and its months. */
export function windowOf(start: string, finish: string) {
  const days = (a: string, b: string) => Math.round((parseDate(b).getTime() - parseDate(a).getTime()) / 864e5);
  const room = Math.max(5, Math.ceil(days(start, finish) * 0.2));
  const from = addDays(start, -room), to = addDays(finish, room);
  const span = days(from, to) + 1;
  const at = (day: string, end = false) => Math.min(100, Math.max(0, (100 * (days(from, day) + (end ? 1 : 0))) / span));
  // A month is named only where its name has room: away from the last one named, and from the edge.
  const all = monthsBetween(from, to).map((m) => ({ key: isoDate(m), left: at(isoDate(m)), label: monthLabel(m) }));
  if (all.length > 1 && all[1].left < 20) all.shift(); // the first month is cut short
  let last = -100;
  const months = all.filter((m) => {
    const room = m.left - last >= 20 && m.left < 84;
    if (room) last = m.left;
    return room;
  });
  return { from, to, at, months };
}
