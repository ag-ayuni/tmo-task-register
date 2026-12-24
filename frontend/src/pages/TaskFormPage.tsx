import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactElement } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';

import { api, ApiError } from '../api/client';
import { isShared, useActivities, useExtraFieldNames, useSaveTask, useTask, useTaskDirectory } from '../api/queries';
import { ExtraFieldsEditor, MAX_EXTRA_FIELDS, TagIcon, extraPayload, extraProblems, newExtraRow, type ExtraRow } from '../components/ExtraFields';
import type { CheckIssue, ListKey, PartnerRow, Priority, Status, Task, TaskFields } from '../api/types';
import { toast } from '../components/Toasts';
import { useAuth } from '../auth/AuthContext';
import { useScope } from '../components/WorkGroupScope';
import BackToRegister from '../components/BackToRegister';
import StatusWorkflow from '../components/StatusWorkflow';
import { useConfirm } from '../components/Confirm';
import { Blocked, ErrorText, Field, ReqBadge, Tip } from '../components/ui';
import { FIELDS, LINK_HINT, MAX_ROWS, PRIORITIES, REQUIREMENT_HINT, REQUIREMENT_LABEL, SECTIONS, STATUS_LABEL, sectionOf, type Requirement } from '../lib/fields';
import { taskDateErrors, useDateRange } from '../lib/dates';
import { fmtDate, workingDays } from '../lib/format';
import { useRefs } from '../lib/useRefs';

type Form = Record<string, string>;
// Each row keeps a key of its own, so removing a row in the middle keeps the others' inputs in place.
type Row = Record<'work_group' | 'role' | 'need' | 'needed_when' | 'their_task_ref', string> & { key: number };

const FK_FIELDS = ['direction', 'workstream', 'sub_objective', 'owner_role'];
let rowKey = 0;
const emptyRow = (): Row => ({ key: ++rowKey, work_group: '', role: '', need: '', needed_when: '', their_task_ref: '' });
const str = (v: unknown) => (v === null || v === undefined ? '' : String(v));
const num = (v: string) => (v ? Number(v) : null);

function toForm(task: Task | undefined, workGroup: number | null): Form {
  const f: Form = {
    work_group: str(task?.work_group ?? workGroup),
    title: task?.title ?? '',
    description: task?.description ?? '',
    priority: task?.priority ?? 'medium',
    status: task?.status ?? 'draft',
    planned_start: str(task?.planned_start),
    planned_finish: str(task?.planned_finish),
  };
  for (const k of FK_FIELDS) f[k] = str(task ? (task as unknown as Record<string, unknown>)[k] : '');
  return f;
}

function toRows(task: Task | undefined): Row[] {
  return (task?.partners ?? []).map((p) => ({
    key: ++rowKey,
    work_group: str(p.work_group),
    role: str(p.role),
    need: p.need ?? '',
    needed_when: str(p.needed_when),
    their_task_ref: p.their_task_ref ?? '',
  }));
}

/**
 * The task as the API takes it, with its partner rows (contributions were removed in 1.41)
 * so rows saved earlier stay as they are.
 */
function toPayload(form: Form, rows: Row[]): Partial<TaskFields> {
  const partners: PartnerRow[] = rows
    .filter((r) => r.work_group)
    .map((r) => ({
      work_group: Number(r.work_group),
      role: num(r.role),
      need: r.need.trim(),
      needed_when: num(r.needed_when),
      their_task_ref: r.their_task_ref.trim().toUpperCase(),
    }));
  const p: Record<string, unknown> = { partners };
  for (const k of FK_FIELDS) p[k] = num(form[k]);
  p.title = form.title;
  p.description = (form.description ?? '').trim();
  p.priority = (form.priority || 'medium') as Priority;
  p.work_group = Number(form.work_group);
  p.planned_start = form.planned_start || null;
  p.planned_finish = form.planned_finish || null;
  p.status = form.status as Status;
  return p as Partial<TaskFields>;
}

/**
 * Their task (1.43): search the partner group's tasks by number or name and pick one. Only a task from the
 * list can be kept: anything else typed is cleared when the field is left, so every link names a real task.
 */
function TheirTask({ id, group, value, onChange }: { id: string; group: number | null; value: string; onChange: (v: string) => void }) {
  const dir = useTaskDirectory(group);
  const tasks = useMemo(() => dir.data ?? [], [dir.data]);
  const picked = tasks.find((t) => t.code.toUpperCase() === value.trim().toUpperCase());
  const [text, setText] = useState<string | null>(null); // what is typed while searching; null = show the pick
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  // 1.50.6: the list floats above the page (it was cut off by the next partner and the form's scroll area):
  // placed under the box, or above it when there is more room there, as wide as it needs to read the titles.
  const box = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const [pos, setPos] = useState<{ left: number; top: number; width: number; maxH: number; up: boolean } | null>(null);
  useLayoutEffect(() => {
    if (!open) { setPos(null); return undefined; }
    const place = () => {
      const r = box.current?.getBoundingClientRect();
      if (!r) return;
      const vw = window.innerWidth, vh = window.innerHeight, gap = 4, edge = 8;
      const width = Math.min(Math.max(r.width, 420), vw - edge * 2);
      const left = Math.min(Math.max(r.left, edge), vw - width - edge);
      const below = vh - r.bottom - gap - edge, above = r.top - gap - edge;
      const up = below < 220 && above > below;
      const maxH = Math.max(120, Math.min(320, up ? above : below));
      setPos({ left, width, maxH, up, top: up ? r.top - gap : r.bottom + gap });
    };
    place();
    window.addEventListener('scroll', place, true);
    window.addEventListener('resize', place);
    return () => { window.removeEventListener('scroll', place, true); window.removeEventListener('resize', place); };
  }, [open]);
  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [active, open]);
  const words = (text ?? '').trim().toLowerCase().split(/\s+/).filter(Boolean);
  const matches = tasks.filter((t) => words.every((w) => `${t.code} ${t.title}`.toLowerCase().includes(w))).slice(0, 50);
  const choose = (code: string) => {
    onChange(code);
    setText(null);
    setOpen(false);
  };
  const leave = () => {
    setOpen(false);
    if (text === null) return;
    const typed = text.trim().toUpperCase();
    if (!typed) {
      // Nothing typed: keep the pick, unless it is not (or no longer) a task of that group.
      setText(null);
      if (value && dir.data && !picked) onChange('');
      return;
    }
    const exact = tasks.find((t) => t.code.toUpperCase() === typed);
    // Not a task of that group: removed, so the link stays consistent.
    if (exact) choose(exact.code); else if (dir.data) { onChange(''); setText(null); }
  };
  const list = `${id}-list`;
  return (
    <div className="tt-combo">
      <input ref={box} id={id} role="combobox" aria-expanded={open} aria-controls={list} aria-autocomplete="list" autoComplete="off"
        disabled={!group} placeholder={group ? 'Search by task number or name' : 'Pick the group first'}
        value={text ?? (picked ? `${picked.code} – ${picked.title}` : value)}
        onFocus={() => { setText(''); setOpen(true); setActive(0); }}
        onChange={(e) => { setText(e.target.value); setOpen(true); setActive(0); }}
        onBlur={leave}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); setActive((a) => Math.min(a + 1, matches.length - 1)); }
          else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
          else if (e.key === 'Enter' && open && matches[active]) { e.preventDefault(); choose(matches[active].code); }
          else if (e.key === 'Escape') { setText(null); setOpen(false); }
        }} />
      {value && !text && (
        <button type="button" className="tt-clear" aria-label="Remove their task" onMouseDown={(e) => e.preventDefault()} onClick={() => { onChange(''); setText(null); }}>✕</button>
      )}
      {open && group && pos && createPortal(
        <ul id={list} ref={listRef} role="listbox" className={`tt-list tt-float${pos.up ? ' up' : ''}`}
          style={{ left: pos.left, width: pos.width, maxHeight: pos.maxH, ...(pos.up ? { bottom: window.innerHeight - pos.top } : { top: pos.top }) }}>
          {dir.isLoading ? <li className="tt-empty">Loading the group's tasks…</li>
            : matches.length ? matches.map((t, k) => (
              <li key={t.id} role="option" aria-selected={k === active} className={k === active ? 'on' : undefined}
                onMouseDown={(e) => { e.preventDefault(); choose(t.code); }} onMouseEnter={() => setActive(k)}>
                <span className="id">{t.code}</span> <span>{t.title}</span>
              </li>
            )) : <li className="tt-empty">{tasks.length ? 'No task of this group matches.' : 'This group has no task yet.'}</li>}
        </ul>,
        document.body,
      )}
    </div>
  );
}

// Row keys only keep inputs in place; they are not data, so they are left out of the comparison.
const snapshot = (f: unknown, r: Row[]) =>
  JSON.stringify([f, r], (k, v) => (k === 'key' ? undefined : v));

/** The form's shape while the task and the lists load, so nothing jumps when they arrive. */
function FormSkeleton() {
  return (
    <div className="panel form-shell">
      <div className="form-hd"><div className="skel" style={{ height: 22, width: 220 }} /></div>
      <div className="form-skel">
        <div>{[0, 1, 2, 3].map((i) => <div key={i} className="skel" style={{ height: 30 }} />)}</div>
        <div>
          <div className="skel" style={{ height: 26, width: '40%' }} />
          <div className="skel" style={{ height: 14, width: '80%' }} />
          {[0, 1, 2].map((i) => <div key={i} className="skel" style={{ height: 40 }} />)}
        </div>
        <div><div className="skel" style={{ height: 60 }} /></div>
      </div>
    </div>
  );
}

export default function TaskFormPage() {
  const { id } = useParams();
  const editing = id ? Number(id) : null;
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { me } = useAuth();
  const { wg } = useScope();
  const refs = useRefs();
  const fetched = useTask(editing);
  // Another group's task (shared part only) can never be edited here.
  const sharedOnly = isShared(fetched.data);
  const existingTask = isShared(fetched.data) ? undefined : fetched.data;
  const save = useSaveTask();
  const acts = useActivities(editing ?? 0, !!editing);
  const range = useDateRange();
  const [form, setForm] = useState<Form | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [section, setSection] = useState(Number(params.get('section') ?? 0));
  const [checks, setChecks] = useState<CheckIssue[]>([]);
  const [checking, setChecking] = useState(false);
  const shell = useRef<HTMLDivElement>(null);
  // What was loaded, to tell whether there are unsaved changes.
  const [initial, setInitial] = useState('');

  const mine = me?.work_groups.map((g) => g.id) ?? [];
  // 1.50: the TMO adds a task straight into the Master Plan (from the Master Plan page, ?plan=1).
  const planMode = !editing && params.get('plan') === '1' && !!(me?.permissions.tmo || me?.permissions.admin);
  // 1.50.3: in the TMO's "Add to Master Plan" form, the additional fields are a step of their own, before Readiness.
  const [extraRows, setExtraRows] = useState<ExtraRow[]>([]);
  // 1.51: the Additional fields step is the TMO role's only (private to it, not for administrators).
  const extraStep = planMode && !!(me?.permissions.tmo || me?.permissions.admin);
  const extraNames = useExtraFieldNames(extraStep);
  const steps = extraStep
    ? [...SECTIONS.slice(0, 3), {
      title: 'Additional fields',
      intro: 'Your own fields on this task, like tags: a name and its text (optional, up to 10). Only the TMO sees them; they can be changed later on the task’s Additional fields tab.',
      fields: ['extra_fields'],
    }, ...SECTIONS.slice(3)]
    : SECTIONS;
  const stepOf = (field: string) => {
    if (field === 'extra_fields') return extraStep ? 3 : -1;
    const i = sectionOf(field);
    return extraStep && i >= 3 ? i + 1 : i;
  };
  const defaultGroup = (wg && (me?.permissions.admin || mine.includes(wg)) ? wg : mine[0]) ?? wg ?? refs.groups[0]?.id ?? null;
  useEffect(() => {
    if (form || !refs.ready) return;
    if (sharedOnly || (editing && !existingTask)) return;
    const f = toForm(existingTask, defaultGroup), r = toRows(existingTask);
    if (planMode) f.status = 'in_master_plan';
    setForm(f);
    setRows(r);
    setInitial(snapshot(f, r));
  }, [form, refs.ready, editing, existingTask, defaultGroup, sharedOnly, planMode]);

  const dirty = !!form && !!initial && (snapshot(form, rows) !== initial || extraRows.some((r) => r.name.trim() || r.value.trim()));
  const confirm = useConfirm();
  // Cancel with unsaved changes asks before leaving the form.
  const cancel = async () => {
    if (dirty && !(await confirm({ title: 'Discard your changes?', message: 'What you changed in this task is not saved yet.', confirmLabel: 'Discard', cancelLabel: 'Keep editing' }))) return;
    navigate(editing ? `/tasks/${editing}` : planMode ? '/master-plan' : '/register');
  };
  // Leaving the page with unsaved changes asks first.
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  // Ctrl+S (Cmd+S on a Mac) saves from any step.
  const submitRef = useRef<() => void>(() => undefined);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        submitRef.current();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  // A new step starts at the top of the form, not wherever the last one was scrolled to.
  const go = (i: number) => {
    setSection(i);
    const top = shell.current?.getBoundingClientRect().top ?? 0;
    if (top < 0) shell.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };


  // Live check: the server checks the unsaved form, half a second after the last change.
  useEffect(() => {
    if (!form?.work_group) return;
    setChecking(true);
    const timer = setTimeout(() => {
      api<{ checks: CheckIssue[] }>('/api/tasks/check-draft/', {
        method: 'POST',
        body: { ...toPayload(form, rows), id: editing ?? undefined },
      })
        .then((r) => setChecks(r.checks ?? []))
        .catch(() => undefined)
        .finally(() => setChecking(false));
    }, 500);
    return () => clearTimeout(timer);
  }, [form, rows, editing]);

  const statusOptions = useMemo<Status[]>(() => {
    if (planMode) return ['in_master_plan'];
    if (existingTask) {
      const current = existingTask.status;
      // The form sets the Focal Point's statuses only; the leader and the TMO decide on the task page.
      return [current, ...existingTask.access.transitions.filter((s) => s !== 'in_master_plan' && s !== 'leader_approved')];
    }
    return me?.permissions.create_tasks ? ['draft', 'needs_completion', 'ready'] : ['draft', 'needs_completion'];
  }, [existingTask, me, planMode]);

  if (sharedOnly) {
    return (
      <Blocked title="This task belongs to another work group" actions={<button type="button" className="btn pri" onClick={() => navigate(`/tasks/${editing}`)}>Open the task</button>}>
        Only its own group can change it. You can still read the links it shares with your group.
      </Blocked>
    );
  }
  if (!form || !refs.ready) return <FormSkeleton />;
  if (existingTask && !existingTask.access.can_edit) {
    const submitted = existingTask.status !== 'draft' && existingTask.status !== 'needs_completion';
    return (
      <Blocked
        title="You cannot change this task"
        actions={<button type="button" className="btn pri" onClick={() => navigate(`/tasks/${existingTask.id}`)}>Back to {existingTask.code}</button>}
      >
        {submitted
          ? 'It has been submitted, so it is locked for its group: the leader, then the TMO, decide on it. A task is edited while it is Draft or Needs completion; the Focal Point can withdraw a task that waits for the leader.'
          : `Only the ${existingTask.work_group_code} Focal Point, its leader and administrators change this task.`}
      </Blocked>
    );
  }

  const set = (k: string) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  const setRow = (i: number, k: keyof Row, v: string) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  // A partner row with no group yet cannot be saved: the live check points at it.
  const rowsWithoutGroup = rows.map((r, i) => (r.work_group ? -1 : i)).filter((i) => i >= 0);
  const localChecks: CheckIssue[] = rowsWithoutGroup.map((i) => ({
    field: `partner_${i + 1}`,
    label: `Partner group ${i + 1}`,
    message: `Partner ${i + 1}: pick the partner group, or remove the row`,
    level: 'error',
  }));
  // The date rules of the API, shown at once: inside the register's range, finish on or after start,
  // and (when the task has activities) still holding every activity.
  const actList = acts.data ?? [];
  const dateErrs = taskDateErrors(form.planned_start, form.planned_finish, range, actList);
  const dateChecks: CheckIssue[] = (['planned_start', 'planned_finish'] as const)
    .filter((k) => dateErrs[k])
    .map((k) => ({ field: k, label: FIELDS[k].label, message: dateErrs[k] as string, level: 'error' }));
  localChecks.push(...dateChecks);
  const xp = extraProblems(extraRows);
  if (extraStep && (xp.dupes.size || xp.unnamed || xp.over)) {
    localChecks.push({
      field: 'extra_fields', label: 'Additional fields', level: 'error',
      message: xp.over ? `Up to ${MAX_EXTRA_FIELDS} fields: remove ${xp.count - MAX_EXTRA_FIELDS}` : xp.dupes.size ? 'A field name is used twice' : 'A field with a text has no name',
    });
  }
  const localFields = new Set(dateChecks.map((c) => c.field));
  const allChecks = [...localChecks, ...checks.filter((c) => !localFields.has(c.field))];
  const wgId = Number(form.work_group);
  const otherGroups = refs.groups.filter((g) => g.id !== wgId);
  const errorsBySection = steps.map((_, i) => allChecks.filter((c) => stepOf(c.field) === i));
  const serverFieldError = (k: string) => (save.error instanceof ApiError ? save.error.fields[k]?.[0] : undefined);
  const listOptions = (key: ListKey) => refs.list(key).map((l) => ({ id: l.id, label: l.value }));
  const groupOptions = otherGroups.map((g) => ({ id: g.id, label: `${g.code} – ${g.name}` }));

  type Option = { id: number | string; label: string; disabled?: boolean };
  const selectEl = (elId: string, value: string, onChange: (v: string) => void, options: Option[]) => (
    <select id={elId} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="" />
      {options.map((o) => <option key={o.id} value={o.id} disabled={o.disabled}>{o.label}</option>)}
    </select>
  );
  const select = (k: string, options: { id: number | string; label: string }[]) =>
    selectEl(`f-${k}`, form[k], (v) => setForm(k === 'work_group' ? { ...form, work_group: v, direction: '', sub_objective: '' } : { ...form, [k]: v }), options);
  const field = (k: string, control: ReactElement, wide = false, localError?: string) => (
    <Field key={k} label={FIELDS[k].label} req={FIELDS[k].req} hint={FIELDS[k].hint} wide={wide} htmlFor={`f-${k}`}>
      {control}
      {(localError || serverFieldError(k)) && <span className="field-error" role="alert">{localError || serverFieldError(k)}</span>}
    </Field>
  );

  const usedGroups = rows.map((r) => r.work_group).filter(Boolean);
  const removeButton = (label: string, onClick: () => void) => (
    <button type="button" className="btn ghost sm rmrow" aria-label={label} onClick={onClick}>✕ Remove</button>
  );
  const partnerRow = (r: Row, i: number) => {
    const group = r.work_group ? Number(r.work_group) : null;
    // A group is named once per task: groups picked on the other rows are not offered again.
    const options = groupOptions.map((o) => ({ ...o, disabled: String(o.id) !== r.work_group && usedGroups.includes(String(o.id)) }));
    return (
      <div className="prow" key={r.key} data-prow={i + 1}>
        <div className="prow-hd">
          <span className="msn">{`Partner ${i + 1}`}</span>
          {removeButton('Remove this partner', () => setRows(rows.filter((_, j) => j !== i)))}
        </div>
        {partnerNote(r)}
        <div className="fgrid g3">
          <Field label="Partner group" req="REQUIRED" hint={LINK_HINT.partner} htmlFor={`p${r.key}-group`}>
            {selectEl(`p${r.key}-group`, r.work_group, (v) => setRow(i, 'work_group', v), options)}
          </Field>
          <Field label="Role" req="REQUIRED" hint={LINK_HINT.role} htmlFor={`p${r.key}-role`}>
            {selectEl(`p${r.key}-role`, r.role, (v) => setRow(i, 'role', v), listOptions('partner_role'))}
          </Field>
          <Field label="When needed" req="REQUIRED" hint={LINK_HINT.when} htmlFor={`p${r.key}-when`}>
            {selectEl(`p${r.key}-when`, r.needed_when, (v) => setRow(i, 'needed_when', v), listOptions('needed'))}
          </Field>
          <Field label="What we need" req="REQUIRED" hint={LINK_HINT.need} wide htmlFor={`p${r.key}-need`}>
            <input id={`p${r.key}-need`} value={r.need} placeholder='e.g. "approved offshore staffing rules"' onChange={(e) => setRow(i, 'need', e.target.value)} />
          </Field>
          <Field label="Their task" req="OPTIONAL" hint={LINK_HINT.their} wide htmlFor={`p${r.key}-their`}>
            <TheirTask id={`p${r.key}-their`} group={group} value={r.their_task_ref} onChange={(v) => setRow(i, 'their_task_ref', v)} />
          </Field>
        </div>
      </div>
    );
  };
  /** Where the request to this partner's leader stands, and what saving will do (1.58: each leader is asked once). */
  const partnerNote = (r: Row) => {
    const p = existingTask?.partners.find((x) => String(x.work_group) === r.work_group);
    if (!p?.review) return null;
    const g = p.work_group_code;
    const theirs = r.their_task_ref.trim().toUpperCase();
    const other = theirs !== (p.their_task_ref ?? '');
    const sameAsk = r.need.trim() === (p.need ?? '') && r.role === str(p.role) && r.needed_when === str(p.needed_when);
    if (p.review === 'rejected') {
      const again = !!p.rejected_task_ref && theirs === p.rejected_task_ref && sameAsk;
      return (
        <p className="prow-note rejected" role="status">
          <b>{`The ${g} leader rejected this link.`}</b>{p.review_note ? ` “${p.review_note}”` : ''}{p.rejected_task_ref ? ` ${p.rejected_task_ref} was unlinked.` : ''}{' '}
          {again ? `To ask for ${p.rejected_task_ref} again, also change what you need or when.`
            : other || !sameAsk ? `Saving asks the ${g} leader again, with your changes.`
              : 'Choose another task or change what you need to ask again, or remove this partner.'}
        </p>
      );
    }
    if (p.review === 'approved') {
      return <p className="prow-note">{other ? `Another task of ${g}: saving asks its leader to approve the new link.` : `The ${g} leader approved this link. Saving the task does not ask again.`}</p>;
    }
    if (p.review === 'pending') return <p className="prow-note">{`Waiting for the ${g} leader. The request was sent once; saving the task does not send it again.`}</p>;
    return null;
  };
  const addPartner = () => rows.length < MAX_ROWS && setRows([...rows, emptyRow()]);

  const panes = [
    <div className="fgrid" key="0">
      {field('work_group', editing
        ? <div className="auto">{refs.group(wgId)?.code} – {refs.group(wgId)?.name}</div>
        : select('work_group', refs.groups.filter((g) => planMode || me?.permissions.admin || mine.includes(g.id)).map((g) => ({ id: g.id, label: `${g.code} – ${g.name}` }))))}
      <div />
      {field('title', <input id="f-title" value={form.title} onChange={set('title')} maxLength={300} />, true)}
      {field('description', (
        <>
          <textarea id="f-description" rows={4} value={form.description ?? ''} onChange={set('description')} maxLength={3000}
            placeholder="Scope, expected result, and anything partner groups or the TMO should know (optional)" />
          <span className="hint r">{`${(form.description ?? '').length} / 3000`}</span>
        </>
      ), true)}
      {field('priority', (
        <select id="f-priority" value={form.priority || 'medium'} onChange={set('priority')}>
          {PRIORITIES.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      ))}
      <div />
      {field('direction', select('direction', refs.directions.filter((d) => d.work_group === wgId).map((d) => ({ id: d.id, label: `${d.code} – ${d.title}` }))), true)}
      {field('workstream', select('workstream', listOptions('workstream')))}
      {field('sub_objective', select('sub_objective', refs.list('sub_objective')
        // Only the task's own group's sub-objectives; a saved one of another group stays visible so it can be changed.
        .filter((l) => !l.work_group || l.work_group === wgId || String(l.id) === String(form.sub_objective))
        .map((l) => ({ id: l.id, label: l.work_group && l.work_group !== wgId ? `${l.value} (${l.work_group_code})` : l.value }))))}
    </div>,
    <div className="stack" key="1">
      <div className="fgrid">{field('owner_role', select('owner_role', listOptions('owner_role')))}</div>
      <div className="fsub">
        <span>
          Partners <ReqBadge req="OPTIONAL" />{' '}
          <Tip text={`Add a partner only when another group works with us on this task, up to ${MAX_ROWS}. For each partner: the group, its role, what we need and when. Their task is optional: when it is empty, that group’s leader approving the link creates a Draft task in their register, linked to this one.`} />
        </span>
        <span className="fcount">{`${rows.length} of ${MAX_ROWS}`}</span>
      </div>
      {rows.length > 0 && <div className="rowlist">{rows.map(partnerRow)}</div>}
      <div className="fadd">
        <button type="button" className="btn sm" id="add-partner" onClick={addPartner} disabled={rows.length >= MAX_ROWS}
          title={rows.length >= MAX_ROWS ? `A task can have up to ${MAX_ROWS} partner groups.` : 'Add a group that works with us on this task.'}>
          + Add partner
        </button>
        {!rows.length && <span className="t2">No partners. Add one when another group works with us on this task.</span>}
      </div>
    </div>,
    <div key="2">
      <div className="fgrid g3">
        {field('planned_start', <input id="f-planned_start" type="date" min={range.min} max={form.planned_finish || range.max} aria-invalid={!!dateErrs.planned_start} value={form.planned_start} onChange={set('planned_start')} />, false, dateErrs.planned_start)}
        {field('planned_finish', <input id="f-planned_finish" type="date" min={form.planned_start || range.min} max={range.max} aria-invalid={!!dateErrs.planned_finish} value={form.planned_finish} onChange={set('planned_finish')} />, false, dateErrs.planned_finish)}
        <Field label="Duration" req="AUTOMATIC" hint="Working days between start and finish, Friday and Saturday off.">
          <div className="auto">{workingDays(form.planned_start || null, form.planned_finish || null) ?? '–'}</div>
        </Field>
      </div>
      <div className="fgrid">
        <Field label="Activities" req="AUTOMATIC" hint="The activities listed for this task. Add them on the task page, Activities tab, once they are known.">
          <div className="auto">{existingTask?.activity_count ?? 0}{editing ? '' : ' (add them after saving)'}</div>
          {actList.length > 0 && (
            <span className="hint">{`Activities run from ${fmtDate(actList.reduce((m, a) => (a.start_date < m ? a.start_date : m), actList[0].start_date))} to ${fmtDate(actList.reduce((m, a) => (a.finish_date > m ? a.finish_date : m), actList[0].finish_date))}: the planned dates must include them.`}</span>
          )}
        </Field>
      </div>
    </div>,
    ...(extraStep ? [
      <div className="stack" key="xf">
        <div className="fsub">
          <span className="xf-step-hd"><TagIcon /> Additional fields</span>
          <span className="fcount">{`${xp.count} of ${MAX_EXTRA_FIELDS}`}</span>
        </div>
        {extraRows.length ? <ExtraFieldsEditor rows={extraRows} onChange={setExtraRows} names={extraNames.data?.names ?? []} listId="xf-names-new" />
          : <p className="t2">No additional fields. They are optional: add one to tag this task with your own information.</p>}
        <div className="fadd">
          <button type="button" className="btn sm xf-add" disabled={extraRows.length >= MAX_EXTRA_FIELDS}
            onClick={() => setExtraRows([...extraRows, newExtraRow()])}>+ Add field</button>
          {extraRows.length >= MAX_EXTRA_FIELDS && <span className="t2 small">{`The ${MAX_EXTRA_FIELDS} fields are used.`}</span>}
        </div>
      </div>,
    ] : []),
    <div className="fgrid" key="3">
      {planMode && (
        <div className="plan-direct" role="note">
          <b>Goes straight into the Master Plan.</b> The task is saved as In Master Plan, without the work group
          leader’s review. Its check must be OK (every red item fixed). Its group then updates its progress as for any
          task in the plan; you can still edit it until its work starts.
        </div>
      )}
      {/* Every task has a readiness status (a new one starts as Draft), so it carries no Required mark. */}
      <Field label={FIELDS.status.label} hint={planMode ? 'Set by the TMO: In Master Plan.' : `${FIELDS.status.hint} A new task starts as Draft.`} htmlFor="f-status">
        <select id="f-status" value={form.status || 'draft'} onChange={set('status')}>
          {statusOptions.map((st) => <option key={st} value={st}>{STATUS_LABEL[st]}</option>)}
        </select>
        {serverFieldError('status') && <span className="field-error" role="alert">{serverFieldError('status')}</span>}
      </Field>
    </div>,
  ];

  // A new task is added from the last step (Readiness), after every step was seen; an existing one can be
  // saved from any step.
  const lastStep = section === steps.length - 1;
  const canSave = !!editing || lastStep;
  const submit = () => {
    const notSaved = (why: string) => toast.error(why, editing ? 'Task not saved yet' : 'Task not created yet');
    if (!form.title.trim()) {
      notSaved('Write the name of the task first.');
      go(0);
      return;
    }
    if (rowsWithoutGroup.length) {
      notSaved('Choose the work group of every partner row, or remove the row.');
      go(1);
      return;
    }
    if (dateChecks.length) {
      notSaved(dateChecks[0].message);
      go(2);
      return;
    }
    if (extraStep && (xp.dupes.size || xp.unnamed || xp.over)) {
      notSaved('Every additional field needs its own name, used once.');
      go(3);
      return;
    }
    save.mutate(
      { id: editing ?? undefined, data: extraStep ? { ...toPayload(form, rows), extra_fields: extraPayload(extraRows) } : toPayload(form, rows) },
      { onSuccess: (task) => navigate(`/tasks/${task.id}`) },
    );
  };
  submitRef.current = () => (canSave ? submit() : go(steps.length - 1));

  return (
    <>
    <BackToRegister />
    <div className="panel form-shell" ref={shell}>
      <div className="form-hd">
        {existingTask && <span className="mono acc">{existingTask.code}</span>}
        <h2>{editing ? 'Edit task' : planMode ? 'Add a task to the Master Plan' : 'New task'}</h2>
        <span className="hint">{planMode
          ? 'Added by the TMO as In Master Plan, without the leader’s review: fill in every Required and Before ready field.'
          : 'Required fields save a draft; Before ready fields make the task ready for the Master Plan.'}</span>
        <span className={`saved ${dirty ? 'dirty' : ''}`}><i />{dirty ? 'Unsaved changes' : editing ? 'No changes yet' : 'Nothing typed yet'}</span>
        <div className="form-progress" aria-hidden="true"><span style={{ ['--p' as string]: `${((section + 1) / steps.length) * 100}%` }} /></div>
      </div>
      {existingTask && <div className="wf-box form-wf"><StatusWorkflow taskId={existingTask.id} status={existingTask.status} compact /></div>}
      <div className="fbody">
        <nav className="fnav" aria-label="Form sections">
          {steps.map((s, i) => {
            const errs = errorsBySection[i].filter((c) => c.level === 'error').length;
            const warns = errorsBySection[i].length - errs;
            return (
              <button key={s.title} type="button" className={section === i ? 'on' : ''} onClick={() => go(i)}>
                <span className="no">{i + 1}</span>
                <span className="nm">{s.title}</span>
                <span className="st">{errs ? <b className="e">{errs}</b> : warns ? <b className="w">{warns}</b> : <span className="okk">✓</span>}</span>
              </button>
            );
          })}
        </nav>
        <div className="fmain">
          <div className="fph"><span className="no">STEP {section + 1} OF {steps.length}</span><h3>{steps[section].title}</h3></div>
          <p className="intro">{steps[section].intro}</p>
          <ErrorText error={save.error} />
          <div className="fpane" key={section}>{panes[section]}</div>
        </div>
        <aside className="fside">
          <h4>Live check <Tip text="Updates as you type. Click a problem to jump to its step. Red must be fixed; amber is still to complete." /><i className={`live-dot ${checking ? 'busy' : ''}`} title={checking ? 'Checking…' : 'Up to date'} /></h4>
          {allChecks.length ? (
            <ul className="issues">
              {allChecks.map((c, i) => (
                <li key={i} className={c.level} role={stepOf(c.field) >= 0 ? 'button' : undefined} tabIndex={0}
                  onClick={() => stepOf(c.field) >= 0 && go(stepOf(c.field))}
                  onKeyDown={(e) => e.key === 'Enter' && stepOf(c.field) >= 0 && go(stepOf(c.field))}>
                  <span className="cl">{c.label}</span><span>{c.message}</span>
                </li>
              ))}
            </ul>
          ) : <div className="ok strong">✓ OK. The task is complete.</div>}
          <div className="flegend">
            {(Object.keys(REQUIREMENT_LABEL) as Requirement[]).map((r) => (
              <span key={r}><b className={`rq-${r}`}>{REQUIREMENT_LABEL[r]}</b> {REQUIREMENT_HINT[r].toLowerCase()}</span>
            ))}
          </div>
        </aside>
      </div>
      <div className="mf">
        <button type="button" className="btn" onClick={() => void cancel()}>Cancel</button>
        <span className="spacer" />
        {canSave && <span className="kbd">Ctrl + S saves</span>}
        <button type="button" className="btn" disabled={section === 0} onClick={() => go(section - 1)}>◀ Back</button>
        {section < steps.length - 1 && <button type="button" className={`btn${canSave ? '' : ' pri'}`} onClick={() => go(section + 1)}>Next ▶</button>}
        {canSave && (
          <button type="button" className="btn pri" onClick={submit} disabled={save.isPending}>
            {save.isPending ? 'Saving…' : editing ? 'Save changes' : planMode ? 'Add to the Master Plan' : 'Add to register'}
          </button>
        )}
      </div>
    </div>
    </>
  );
}
