import type { ExtraField } from '../api/types';

/**
 * Search on the TMO's additional fields (1.50.2), for the Master Plan and the Execution tracker.
 *
 * - Words: every word must appear in the task's fields, in a name or a text ("board 2027").
 * - name: text  → only in that field ("contract: PO-44" finds a field whose name has "contract" and whose
 *   text has "PO-44"); "name:" alone finds tasks that have such a field, whatever its text.
 * Case and extra spaces do not matter.
 */
const norm = (s: string) => s.toLowerCase().replace(/\s+/g, ' ').trim();

export function parseExtraQuery(query: string): { name: string; text: string } | null {
  const q = norm(query);
  if (!q) return null;
  const at = q.indexOf(':');
  return at >= 0 ? { name: q.slice(0, at).trim(), text: q.slice(at + 1).trim() } : { name: '', text: q };
}

const words = (s: string) => s.split(' ').filter(Boolean);
const hasAll = (hay: string, ws: string[]) => ws.every((w) => hay.includes(w));

/** The fields that make a task match the query ([] when it does not match). */
export function matchingFields(fields: ExtraField[] | undefined, query: string): ExtraField[] {
  const q = parseExtraQuery(query);
  const list = fields ?? [];
  if (!q) return [];
  if (q.name || query.includes(':')) {
    return list.filter((f) => hasAll(norm(f.name), words(q.name)) && hasAll(norm(f.value), words(q.text)));
  }
  const ws = words(q.text);
  const all = norm(list.map((f) => `${f.name} ${f.value}`).join(' '));
  if (!hasAll(all, ws)) return [];
  return list.filter((f) => ws.some((w) => norm(`${f.name} ${f.value}`).includes(w)));
}

export const matchesExtra = (fields: ExtraField[] | undefined, query: string) =>
  !parseExtraQuery(query) || matchingFields(fields, query).length > 0;
