import { useMemo, useState } from 'react';

import { ApiError } from '../api/client';
import { useActivities, useProgressDecide, useProgressHistory, useProgressRequest, useProgressWithdraw } from '../api/queries';
import type { Activity, Lookup, ProgressState, ProgressUpdate, Task } from '../api/types';
import { useRefs } from '../lib/useRefs';
import { useConfirmWithReason } from './Confirm';
import { Empty, ErrorText, Loading, useTablePage } from './ui';
import { fmtDate, fmtStamp, todayIso } from '../lib/format';
import { plannedPercentOf, scheduleOf } from '../lib/schedule';
import PlanVsActual from './PlanVsActual';

/**
 * Progress of a task in the Master Plan (1.43; configurable statuses since 1.44). The group's Focal Point
 * (or leader) updates each activity: its status (Reference data › Activity / Task statuses), % done, actual
 * start and finish. The task's progress is worked out from them and is read only: its % is the average of
 * its activities weighted by their planned working days; it is finished when all are, not started while none
 * has started, otherwise under way with the most serious status of its activities under way. The change goes
 * to the TMO, who approves it (then it shows in the plan) or rejects it with a reason.
 */

/** The three phases every status belongs to. */
export const PROGRESS_STATES: { id: ProgressState; label: string; tone: string }[] = [
  { id: 'not_started', label: 'Not started', tone: 'var(--ink3)' },
  { id: 'in_progress', label: 'Under way', tone: 'var(--accent)' },
  { id: 'completed', label: 'Finished', tone: 'var(--ok)' },
];
export const progressLabel = (s: ProgressState) => PROGRESS_STATES.find((p) => p.id === s)?.label ?? s;

/** A status pill (its own name, coloured by phase; amber when it asks for a reason), a bar and the %. */
export function ProgressCell({ state, percent, label, alert }: { state: ProgressState; percent: number; label?: string; alert?: boolean }) {
  const p = PROGRESS_STATES.find((x) => x.id === state) ?? PROGRESS_STATES[0];
  return (
    <div className="pg-cell">
      <span className={`pg-pill pg-${state}${alert ? ' pg-alert' : ''}`}>{label || p.label}</span>
      <span className="pg-bar" aria-label={`${percent}% done`}><i style={{ ['--w' as string]: `${percent}%`, ['--c' as string]: alert ? 'var(--warn)' : p.tone }} /></span>
      <b className="mono small">{percent}%</b>
    </div>
  );
}

type Values = { status: number | null; progress_percent: number; actual_start: string | null; actual_finish: string | null };

const same = (a: Values, b: Values) =>
  a.status === b.status && a.progress_percent === b.progress_percent && a.actual_start === b.actual_start && a.actual_finish === b.actual_finish;

/** The statuses, with helpers. */
function useStatuses() {
  const refs = useRefs();
  const list = refs.list('progress_status');
  return useMemo(() => {
    const byId = new Map(list.map((s) => [s.id, s]));
    const core = (phase: ProgressState) => list.find((s) => s.semantic === `status_${phase}`) ?? list.find((s) => s.phase === phase);
    return { list, byId, core, phaseOf: (id: number | null) => (id && byId.get(id)?.phase) || 'not_started' as ProgressState };
  }, [list]);
}

/** The same rule as the server (apps/register/progress.py, rollup). */
function rollup(rows: { v: Values; w: number }[], st: ReturnType<typeof useStatuses>): Values {
  const none: Values = { status: st.core('not_started')?.id ?? null, progress_percent: 0, actual_start: null, actual_finish: null };
  if (!rows.length) return none;
  const phases = new Set(rows.map((r) => st.phaseOf(r.v.status)));
  const total = rows.reduce((n, r) => n + r.w, 0);
  const pct = Math.round(rows.reduce((n, r) => n + r.v.progress_percent * r.w, 0) / total);
  const starts = rows.map((r) => r.v.actual_start).filter(Boolean).sort() as string[];
  if (phases.size === 1 && phases.has('completed')) {
    const finishes = rows.map((r) => r.v.actual_finish).filter(Boolean).sort() as string[];
    return { status: st.core('completed')?.id ?? null, progress_percent: 100, actual_start: starts[0] ?? null, actual_finish: finishes.at(-1) ?? null };
  }
  if (phases.size === 1 && phases.has('not_started')) return none;
  const underWay = rows.map((r) => (r.v.status ? st.byId.get(r.v.status) : undefined)).filter((s): s is Lookup => !!s && s.phase === 'in_progress');
  const worst = underWay.sort((a, b) => b.sort_order - a.sort_order || b.id - a.id)[0];
  return { status: (worst ?? st.core('in_progress'))?.id ?? null, progress_percent: Math.min(99, pct), actual_start: starts[0] ?? null, actual_finish: null };
}

/** Clean one set of values like the server does, and say what is wrong (field → message). */
function clean(v: Values, st: ReturnType<typeof useStatuses>, plannedStart?: string | null): { v: Values; errors: Partial<Record<keyof Values, string>> } {
  const today = todayIso();
  const phase = st.phaseOf(v.status);
  const errors: Partial<Record<keyof Values, string>> = {};
  if (!v.status) errors.status = 'Pick a status.';
  if (phase === 'not_started') return { v: { ...v, progress_percent: 0, actual_start: null, actual_finish: null }, errors };
  const out = { ...v };
  if (!out.actual_start) errors.actual_start = 'Give the actual start.';
  else if (out.actual_start > today) errors.actual_start = 'Not in the future.';
  else if (plannedStart && (Date.parse(plannedStart) - Date.parse(out.actual_start)) / 864e5 > 366) errors.actual_start = 'More than a year before the planned start: check it.';
  if (phase === 'in_progress') {
    out.actual_finish = null;
    out.progress_percent = Math.max(0, Math.min(99, out.progress_percent));
  } else {
    out.progress_percent = 100;
    if (!out.actual_finish) errors.actual_finish = 'Give the actual finish.';
    else if (out.actual_finish > today) errors.actual_finish = 'Not in the future.';
    else if (out.actual_start && out.actual_finish < out.actual_start) errors.actual_finish = 'Not before the actual start.';
  }
  return { v: out, errors };
}

function ValuesEditor({ v, onChange, idp, st, errors }: { v: Values; onChange: (v: Values) => void; idp: string; st: ReturnType<typeof useStatuses>; errors: Partial<Record<keyof Values, string>> }) {
  const today = todayIso();
  const phase = st.phaseOf(v.status);
  const pick = (id: number) => {
    const next = st.phaseOf(id);
    onChange({
      ...v,
      status: id,
      progress_percent: next === 'completed' ? 100 : next === 'not_started' ? 0 : Math.min(99, v.progress_percent || 10),
      actual_start: next === 'not_started' ? null : v.actual_start,
      actual_finish: next === 'completed' ? v.actual_finish : null,
    });
  };
  return (
    <div className="tp-edit">
      <label className="tp-f tp-status"><span>Status</span>
        <select id={`${idp}-s`} value={v.status ?? ''} onChange={(e) => pick(Number(e.target.value))} aria-invalid={!!errors.status}>
          {!v.status && <option value="">Choose…</option>}
          {PROGRESS_STATES.map((p) => (
            <optgroup key={p.id} label={p.label}>
              {st.list.filter((s) => s.phase === p.id).map((s) => <option key={s.id} value={s.id} title={s.definition}>{s.value}</option>)}
            </optgroup>
          ))}
        </select>
      </label>
      <div className="tp-f tp-pct"><span>% done</span>
        <div className="tp-slider">
          <input type="range" min={0} max={phase === 'completed' ? 100 : 99} step={5} value={v.progress_percent} disabled={phase !== 'in_progress'}
            aria-label="% done" onChange={(e) => onChange({ ...v, progress_percent: Number(e.target.value) })}
            style={{ ['--p' as string]: `${v.progress_percent}%` }} />
          <input type="number" min={0} max={99} inputMode="numeric" value={v.progress_percent} disabled={phase !== 'in_progress'} aria-label="% done (number)"
            onChange={(e) => onChange({ ...v, progress_percent: Math.max(0, Math.min(99, Math.round(Number(e.target.value) || 0))) })} />
        </div>
      </div>
      <label className="tp-f"><span>Actual start</span>
        <input type="date" max={today} disabled={phase === 'not_started'} value={v.actual_start ?? ''} aria-invalid={!!errors.actual_start}
          onChange={(e) => onChange({ ...v, actual_start: e.target.value || null })} />
      </label>
      <label className="tp-f"><span>Actual finish</span>
        <input type="date" min={v.actual_start ?? undefined} max={today} disabled={phase !== 'completed'} value={v.actual_finish ?? ''} aria-invalid={!!errors.actual_finish}
          onChange={(e) => onChange({ ...v, actual_finish: e.target.value || null })} />
      </label>
      {Object.values(errors).filter(Boolean).length > 0 && <span className="field-error tp-err">{Object.values(errors).filter(Boolean).join(' ')}</span>}
    </div>
  );
}

const weight = (a: Activity) => Math.max(1, a.duration_days ?? 1);
const valuesOf = (x: { progress_status?: number | null; progress_percent?: number; actual_start?: string | null; actual_finish?: string | null } | undefined, fallback: number | null): Values => ({
  status: x?.progress_status ?? fallback,
  progress_percent: x?.progress_percent ?? 0,
  actual_start: x?.actual_start ?? null,
  actual_finish: x?.actual_finish ?? null,
});

export default function TaskProgress({ task }: { task: Task }) {
  const acts = useActivities(task.id);
  const history = useProgressHistory(task.id);
  const ask = useProgressRequest();
  const decide = useProgressDecide();
  const withdraw = useProgressWithdraw();
  const confirmWithReason = useConfirmWithReason();
  const st = useStatuses();
  const canEdit = !!task.access.can_progress;
  const tmo = !!task.access.can_decide_progress;
  const pending = history.data?.find((u) => u.decision === 'pending') ?? null;
  const lastDecided = history.data?.find((u) => u.decision === 'approved' || u.decision === 'rejected') ?? null;
  const list = useMemo(() => acts.data ?? [], [acts.data]);
  const notStarted = st.core('not_started')?.id ?? null;

  const [draft, setDraft] = useState<Record<number, Values> | null>(null);
  const [taskDraft, setTaskDraft] = useState<Values | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const start = useMemo(() => {
    const out: Record<number, Values> = {};
    for (const a of list) {
      const row = pending?.activities?.find((r) => r.activity === a.id);
      out[a.id] = valuesOf(row ?? a, notStarted);
    }
    return out;
  }, [list, pending, notStarted]);
  const current = draft ?? start;
  const currentTask = taskDraft ?? valuesOf(pending && !list.length ? pending : task, notStarted);
  const page = useTablePage(list, 10);

  if (acts.isLoading || history.isLoading) return <Loading />;
  if (acts.error || history.error) return <ErrorText error={acts.error || history.error} />;

  const hasActs = list.length > 0;
  const cleaned = hasActs ? list.map((a) => ({ a, ...clean(current[a.id], st, a.start_date) })) : [];
  const taskClean = clean(currentTask, st, task.planned_start);
  const preview = hasActs ? rollup(cleaned.map((r) => ({ v: r.v, w: weight(r.a) })), st) : taskClean.v;
  const changedRows = cleaned.filter((r) => !same(r.v, valuesOf(r.a, notStarted)));
  const rowErrors = changedRows.some((r) => Object.keys(r.errors).length);
  const taskErrors = !hasActs && Object.keys(taskClean.errors).length > 0;
  const noteText = note ?? (pending?.note ?? '');
  const reasons = hasActs
    ? changedRows.map((r) => st.byId.get(r.v.status ?? 0)).filter((s) => s?.needs_reason).map((s) => s?.value)
    : st.byId.get(taskClean.v.status ?? 0)?.needs_reason && !same(taskClean.v, valuesOf(task, notStarted)) ? [st.byId.get(taskClean.v.status ?? 0)?.value] : [];
  const needNote = reasons.length > 0 && !noteText.trim();
  const nothing = hasActs ? !changedRows.length && !noteText.trim() : same(taskClean.v, valuesOf(task, notStarted)) && !noteText.trim();
  const fieldErr = ask.error instanceof ApiError ? ask.error : null;
  const label = (id: number | null, phase?: ProgressState) => (id && st.byId.get(id)?.value) || progressLabel(phase ?? st.phaseOf(id));
  const alert = (id: number | null) => !!(id && st.byId.get(id)?.needs_reason);

  const send = () => {
    const body = hasActs
      ? { note: noteText, activities: changedRows.map((r) => ({ activity: r.a.id, status: r.v.status ?? undefined, progress_percent: r.v.progress_percent, actual_start: r.v.actual_start, actual_finish: r.v.actual_finish })) }
      : { note: noteText, status: taskClean.v.status ?? undefined, progress_percent: taskClean.v.progress_percent, actual_start: taskClean.v.actual_start, actual_finish: taskClean.v.actual_finish };
    ask.mutate({ taskId: task.id, body }, { onSuccess: () => { setDraft(null); setTaskDraft(null); setNote(null); } });
  };
  const reject = async (u: ProgressUpdate) => {
    const reason = await confirmWithReason({
      title: 'Reject this progress change?',
      message: <><p className="confirm-subject">{task.code} – {task.title}</p><p>The plan keeps what it shows now; the group sees your reason.</p></>,
      confirmLabel: 'Reject',
      reason: { label: 'Why', required: true, placeholder: 'For example: the build has not started yet' },
    });
    if (reason !== null) decide.mutate({ id: u.id, decision: 'rejected', note: reason });
  };

  const approved = valuesOf(task, notStarted);
  // 1.49: each activity's weight is its share of the planned duration (working days); the task's planned %
  // by today is the same weighted mix of its activities' planned %.
  const totalW = list.reduce((n, a) => n + weight(a), 0) || 1;
  const plannedOf = (a: Activity) => plannedPercentOf(a.start_date, a.finish_date);
  const datedActs = list.filter((a) => plannedOf(a) !== null);
  const dw = datedActs.reduce((n, a) => n + weight(a), 0);
  const taskPlanned = dw ? Math.round(datedActs.reduce((n, a) => n + (plannedOf(a) ?? 0) * weight(a), 0) / dw) : plannedPercentOf(task.planned_start, task.planned_finish);
  const showingPending = pending && draft === null && taskDraft === null;
  return (
    <div className="panel stack tp">
      <div className="sech">
        <h4>Progress in the plan</h4>
        {tmo && pending && (
          <span className="tp-actions">
            <button type="button" className="btn sm pri" onClick={() => decide.mutate({ id: pending.id, decision: 'approved' })} disabled={decide.isPending}>Approve the change</button>
            <button type="button" className="btn sm danger" onClick={() => void reject(pending)} disabled={decide.isPending}>Reject</button>
          </span>
        )}
      </div>
      <div className="tp-summary">
        <div>
          <span className="t2 small">In the plan (approved)</span>
          <ProgressCell state={task.progress ?? 'not_started'} percent={approved.progress_percent} label={label(approved.status, task.progress)} alert={alert(approved.status)} />
          <span className="mono small t2">{`Actual ${fmtDate(approved.actual_start) || '—'} → ${fmtDate(approved.actual_finish) || '—'}`}</span>
        </div>
        {(canEdit || pending) && (
          <div>
            <span className="t2 small">{showingPending ? 'Waiting for the TMO' : 'With your changes'}</span>
            <ProgressCell state={st.phaseOf(preview.status)} percent={preview.progress_percent} label={label(preview.status)} alert={alert(preview.status)} />
            <span className="mono small t2">{`Actual ${fmtDate(preview.actual_start) || '—'} → ${fmtDate(preview.actual_finish) || '—'}`}</span>
          </div>
        )}
        <div>
          <span className="t2 small">Planned by today against actual</span>
          <PlanVsActual actual={approved.progress_percent} planned={taskPlanned} schedule={scheduleOf(approved.progress_percent, taskPlanned, task.progress === 'completed')} />
        </div>
        <p className="t2 small tp-rule">
          {hasActs
            ? 'The task follows its activities (read only): each activity weighs its share of the planned duration (working days), shown on it; the task is finished when all are; otherwise it takes the most serious status of its activities under way.'
            : 'This task has no activities: its progress is updated as a whole.'}
        </p>
      </div>
      {pending && (
        <div className="tp-note pending" role="note">
          <b>A change waits for the TMO.</b> {`Asked by ${pending.requested_by}, ${fmtStamp(pending.requested_at)}.`}{pending.note ? ` “${pending.note}”` : ''}
          {pending.can_withdraw !== false && canEdit && <button type="button" className="btn sm ghost" onClick={() => withdraw.mutate(pending.id)}>Withdraw</button>}
        </div>
      )}
      {!pending && lastDecided?.decision === 'rejected' && (
        <div className="tp-note rejected" role="note"><b>The TMO rejected the last change:</b> {lastDecided.decision_note}</div>
      )}
      <ErrorText error={ask.error || decide.error || withdraw.error} />

      {hasActs ? (
        <>
          <div className="tp-rows">
            {page.rows.map((a) => {
              const r = cleaned.find((x) => x.a.id === a.id);
              const changed = !!r && !same(r.v, valuesOf(a, notStarted));
              const waiting = pending?.activities?.find((x) => x.activity === a.id);
              return (
                <article key={a.id} className={`tp-row${changed ? ' tp-changed' : ''}`}>
                  <div className="tp-row-h">
                    <div><span className="id">{a.code}</span> <b>{a.name}</b>
                      <div className="t2 small">{`${a.owner_name || 'No owner'} · planned ${fmtDate(a.start_date)} → ${fmtDate(a.finish_date)} (${a.duration_days ?? '?'} working days)`}</div>
                      <div className="tp-weight small">
                        <span data-tip="Its share of the task's progress: its planned working days over all the activities'">{`Weight ${Math.round((100 * weight(a)) / totalW)}%`}</span>
                        {plannedOf(a) !== null && <span>{`Planned by today ${plannedOf(a)}%`}</span>}
                        {plannedOf(a) !== null && (() => { const rag = scheduleOf(a.progress_percent ?? 0, plannedOf(a), a.progress === 'completed'); return rag ? <span className={`pva-chip rag-${rag}`}>{rag === 'green' ? 'On track' : rag === 'amber' ? 'Slightly behind' : 'Behind plan'}</span> : null; })()}
                      </div>
                    </div>
                    <div className="tp-now"><span className="t2 small">In the plan</span>
                      <ProgressCell state={a.progress ?? 'not_started'} percent={a.progress_percent ?? 0} label={label(a.progress_status ?? null, a.progress)} alert={alert(a.progress_status ?? null)} />
                    </div>
                  </div>
                  {canEdit ? (
                    <ValuesEditor v={current[a.id]} idp={`a${a.id}`} st={st} errors={changed && r ? r.errors : {}} onChange={(nv) => setDraft({ ...current, [a.id]: nv })} />
                  ) : waiting ? (
                    <div className="tp-wait"><span className="t2 small">Waiting change:</span> <ProgressCell state={waiting.progress} percent={waiting.progress_percent} label={waiting.status_label} alert={alert(waiting.progress_status ?? null)} /></div>
                  ) : null}
                </article>
              );
            })}
          </div>
          {page.pager}
        </>
      ) : canEdit ? (
        <article className="tp-row">
          <ValuesEditor v={currentTask} idp="task" st={st} errors={same(currentTask, valuesOf(task, notStarted)) ? {} : taskClean.errors} onChange={setTaskDraft} />
        </article>
      ) : !pending && <Empty>No progress change has been asked for yet.</Empty>}

      {canEdit && (
        <div className="tp-send">
          <label className="fld tp-note-f">
            <span>{reasons.length ? `Reason for the TMO (required: ${reasons.join(', ')})` : 'Note for the TMO (optional)'}</span>
            <textarea rows={2} maxLength={500} value={noteText} onChange={(e) => setNote(e.target.value)} aria-invalid={needNote}
              placeholder={reasons.length ? 'What happened, and what is being done about it' : 'What was done, or what holds the work up'} />
          </label>
          {fieldErr?.fields.activities && <span className="field-error">{fieldErr.fields.activities[0]}</span>}
          <div className="tp-send-row">
            <span className="t2 small">{hasActs ? `${changedRows.length} activit${changedRows.length === 1 ? 'y' : 'ies'} changed. ` : ''}Nothing shows in the plan until the TMO approves.</span>
            {(draft || taskDraft || note !== null) && <button type="button" className="btn sm ghost" onClick={() => { setDraft(null); setTaskDraft(null); setNote(null); }}>Undo my changes</button>}
            <button type="button" className="btn pri" onClick={send} disabled={ask.isPending || nothing || rowErrors || taskErrors || needNote}
              data-tip={needNote ? 'Write the reason first' : rowErrors || taskErrors ? 'Correct the dates or the status first' : undefined}>
              {ask.isPending ? 'Sending…' : pending ? 'Send to the TMO (replaces the waiting change)' : 'Send to the TMO'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
