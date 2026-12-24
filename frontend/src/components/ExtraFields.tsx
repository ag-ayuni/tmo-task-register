import { useEffect, useMemo, useRef, useState } from 'react';

import { useExtraFields, useSaveExtraFields } from '../api/queries';
import type { ExtraField } from '../api/types';
import { ErrorText, Panel } from './ui';

/**
 * Additional fields (1.50, look of 1.50.1): name and text pairs the TMO keeps on a task, like tags, for its
 * own follow-up (a contract reference, a board item, a budget line…). Seen and changed only by users with
 * the TMO officer role and administrators (1.52), whatever the task's status; up to 10 per task.
 *
 * Shown as coloured tags; "Edit fields" turns them into coloured name chips with their text beside them.
 * A field name keeps its colour on every task (the colour comes from the name), so the same tag is
 * recognised at a glance. Names already used on other tasks are suggested.
 */
export const MAX_EXTRA_FIELDS = 10;
const COLOURS = 8;
export type ExtraRow = ExtraField & { key: number };
type Row = ExtraRow;
let k = 0;
export const newExtraRow = (): ExtraRow => ({ name: '', value: '', key: ++k });
const withKeys = (rows: ExtraField[]): Row[] => rows.map((r) => ({ ...r, key: ++k }));
const plain = (rows: Row[]) => JSON.stringify(rows.map(({ name, value }) => [name.trim(), value.trim()]));

/** Names used twice (lower case), names missing while a text is typed, and the count of named fields. */
export function extraProblems(rows: ExtraRow[]) {
  const seen = new Map<string, number>();
  rows.forEach((r) => { const n = r.name.trim().toLowerCase(); if (n) seen.set(n, (seen.get(n) ?? 0) + 1); });
  const dupes = new Set([...seen].filter(([, n]) => n > 1).map(([name]) => name));
  const unnamed = rows.some((r) => !r.name.trim() && r.value.trim());
  const count = rows.filter((r) => r.name.trim()).length;
  return { dupes, unnamed, count, over: count > MAX_EXTRA_FIELDS };
}

/** The fields to send: named ones only, trimmed. */
export const extraPayload = (rows: ExtraRow[]): ExtraField[] =>
  rows.filter((r) => r.name.trim()).map((r) => ({ name: r.name.trim(), value: r.value.trim() }));

/**
 * The editor: a coloured name chip and its text per field, a remove button, name suggestions (used on the
 * task's tab and in the TMO's "Add to Master Plan" form, 1.50.3).
 */
export function ExtraFieldsEditor({ rows, onChange, names, listId = 'xf-names' }: {
  rows: ExtraRow[]; onChange: (rows: ExtraRow[]) => void; names: string[]; listId?: string;
}) {
  const { dupes } = extraProblems(rows);
  const set = (i: number, key: 'name' | 'value', v: string) => onChange(rows.map((r, j) => (j === i ? { ...r, [key]: v } : r)));
  return (
    <div className="xf-edit" role="group" aria-label="Edit the additional fields">
      {rows.map((r, i) => {
        const dup = dupes.has(r.name.trim().toLowerCase());
        const noName = !r.name.trim() && !!r.value.trim();
        return (
          <div className={`xf-line xc${tagColour(r.name)}`} key={r.key}>
            <label className="xf-chip">
              <TagIcon />
              <input id={`xf-name-${r.key}`} aria-label={`Field name ${i + 1}`} list={listId} maxLength={60} value={r.name}
                placeholder="Field name" aria-invalid={dup || noName} onChange={(e) => set(i, 'name', e.target.value)} />
            </label>
            <input className="xf-text" aria-label={`Text of ${r.name || `field ${i + 1}`}`} maxLength={1000} value={r.value}
              placeholder="Text" onChange={(e) => set(i, 'value', e.target.value)} />
            <button type="button" className="xf-remove" aria-label={`Remove ${r.name || `field ${i + 1}`}`} title="Remove this field"
              onClick={() => onChange(rows.filter((_, j) => j !== i))}>×</button>
            {(dup || noName) && <span className="field-error xf-err" role="alert">{dup ? 'This name is used twice.' : 'Give the field a name.'}</span>}
          </div>
        );
      })}
      <datalist id={listId}>{names.map((n) => <option key={n} value={n} />)}</datalist>
    </div>
  );
}

/** The colour of a field name: the same name, whatever its case or spacing, always gets the same one. */
export function tagColour(name: string): number {
  const s = name.trim().toLowerCase().replace(/\s+/g, ' ');
  if (!s) return 0;
  let h = 0;
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return (h % COLOURS) + 1;
}

export function TagIcon() {
  return (
    <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">
      <path d="M2 2.8v4.4l6.6 6.6a1 1 0 0 0 1.4 0l3.8-3.8a1 1 0 0 0 0-1.4L7.2 2H2.8a.8.8 0 0 0-.8.8z" />
      <circle cx="5" cy="5" r="1" fill="currentColor" stroke="none" />
    </svg>
  );
}

export default function ExtraFields({ taskId }: { taskId: number }) {
  const q = useExtraFields(taskId, true);
  const save = useSaveExtraFields(taskId);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [initial, setInitial] = useState('');
  const [editing, setEditing] = useState(false);
  const focusKey = useRef<number | null>(null);

  useEffect(() => {
    if (!q.data) return;
    const r = withKeys(q.data.fields);
    setRows(r);
    setInitial(plain(r));
  }, [q.data]);

  // A newly added field gets the cursor in its name.
  useEffect(() => {
    if (focusKey.current === null) return;
    document.getElementById(`xf-name-${focusKey.current}`)?.focus();
    focusKey.current = null;
  });

  const names = q.data?.names ?? [];
  const problems = useMemo(() => extraProblems(rows ?? []), [rows]);

  if (q.error) return <ErrorText error={q.error} />;
  if (!rows) return <Panel title="Additional fields"><div className="skel" style={{ height: 80 }} /></Panel>;

  const saved = q.data?.fields ?? [];
  const dirty = plain(rows) !== initial;
  const { dupes, unnamed, over, count } = problems;
  const full = rows.length >= MAX_EXTRA_FIELDS;
  const add = () => {
    if (full) return;
    const row = { name: '', value: '', key: ++k };
    focusKey.current = row.key;
    setRows([...rows, row]);
    setEditing(true);
  };
  const cancel = () => { setRows(withKeys(saved)); setEditing(false); save.reset(); };
  const submit = () => save.mutate(extraPayload(rows), { onSuccess: () => setEditing(false) });

  return (
    <Panel
      title="Additional fields"
      tip="Your own fields on this task, like tags: a name and its text. Only the TMO sees them. A field name keeps its colour on every task, and names used on other tasks are suggested."
      className="xf"
      actions={(
        <span className="xf-count" aria-label={`${count} of ${MAX_EXTRA_FIELDS} fields`}>
          <span className="xf-meter" aria-hidden="true"><i style={{ width: `${Math.min(100, (count / MAX_EXTRA_FIELDS) * 100)}%` }} /></span>
          {count} / {MAX_EXTRA_FIELDS}
        </span>
      )}
    >
      <p className="xf-intro"><TagIcon /> Only the TMO sees this tab. Every change is kept in the audit trail.</p>

      {!editing && (
        saved.length ? (
          <ul className="xf-tags" aria-label="Additional fields">
            {saved.map((f) => (
              <li key={f.name} className={`xf-tag xc${tagColour(f.name)}`}>
                <span className="xf-tag-name"><TagIcon />{f.name}</span>
                <span className={`xf-tag-val${f.value ? '' : ' empty'}`}>{f.value || 'no text'}</span>
              </li>
            ))}
          </ul>
        ) : (
          <div className="xf-empty">
            <span className="xf-empty-ico"><TagIcon /></span>
            <div>
              <b>No additional fields yet</b>
              <span>Tag this task with your own information: a name and its text, up to {MAX_EXTRA_FIELDS}.</span>
            </div>
          </div>
        )
      )}

      {editing && (
        <>
          {rows.length === 0 && <p className="t2 small">No fields. Add one, or save to remove them all.</p>}
          <ExtraFieldsEditor rows={rows} onChange={setRows} names={names} />
        </>
      )}
      {over && <p className="field-error" role="alert">{`Up to ${MAX_EXTRA_FIELDS} fields per task: remove ${count - MAX_EXTRA_FIELDS}.`}</p>}
      <ErrorText error={save.error} />

      <div className="xf-actions">
        <button type="button" className="btn sm xf-add" onClick={add} disabled={full}
          title={full ? `Up to ${MAX_EXTRA_FIELDS} fields per task.` : 'Add a field'}>+ Add field</button>
        {full && <span className="t2 small">{`The ${MAX_EXTRA_FIELDS} fields are used.`}</span>}
        <span className="spacer" />
        {editing ? (
          <>
            <button type="button" className="btn sm ghost" onClick={cancel}>Cancel</button>
            <button type="button" className="btn sm pri" disabled={!dirty || dupes.size > 0 || unnamed || over || save.isPending} onClick={submit}>
              {save.isPending ? 'Saving…' : 'Save fields'}
            </button>
          </>
        ) : saved.length > 0 && <button type="button" className="btn sm" onClick={() => setEditing(true)}>Edit fields</button>}
      </div>
    </Panel>
  );
}
