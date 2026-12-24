import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';

import { ApiError } from '../api/client';
import { isShared, useActivities, useDecide, useExtraFields, useNeededBy, useResource, useTask, useTransition } from '../api/queries';
import ExtraFields from '../components/ExtraFields';
import type { Activity, Decision, PartnerLink, PartnerRow, SharedTask, Status, Task, TaskRef } from '../api/types';
import ActivityForm from '../components/ActivityForm';
import { ACTION, ActionCallout } from '../components/ActionCenter';
import BackToRegister from '../components/BackToRegister';
import PriorityPill from '../components/PriorityPill';
import StatusWorkflow from '../components/StatusWorkflow';
import TaskProgress, { ProgressCell } from '../components/TaskProgress';
import DecisionDialog, { DecisionButtons, type DecisionTarget } from '../components/DecisionDialog';
import { useConfirm, useConfirmWithReason } from '../components/Confirm';
import { ApprovalBadge, CheckBadge, ConfirmButton, Empty, ErrorText, Loading, StatusPill, Tip, useTablePage } from '../components/ui';
import { FIELDS, MAX_ROWS } from '../lib/fields';
import { fmtDate, fmtStamp } from '../lib/format';
import { useRefs, type Refs } from '../lib/useRefs';

const TRANSITION_LABEL: Record<Status, string> = {
  draft: 'Back to draft',
  needs_completion: 'Mark needs completion',
  ready: 'Submit to the leader',
  leader_approved: 'Mark Leader Approved',
  in_master_plan: 'Include in Master Plan',
};

/** The button text for a move, which depends on where the task is now. */
const moveLabel = (from: Status, to: Status) =>
  from === 'ready' && to === 'draft' ? 'Withdraw to draft'
    : from === 'in_master_plan' && to === 'needs_completion' ? 'Unlock and send back to the group'
    : from === 'leader_approved' && to === 'needs_completion' ? 'Send back to the group'
    : TRANSITION_LABEL[to];


function Row({ field, label, hint, value, refs, raw }: { field?: string; label?: string; hint?: string; value?: unknown; refs?: Refs; raw?: ReactNode }) {
  const def = field ? FIELDS[field] : undefined;
  const lookup = refs && def?.list && typeof value === 'number' ? refs.lookup(value) : undefined;
  const text = raw ?? (lookup ? lookup.value : (value as string | null));
  const empty = text === null || text === undefined || text === '';
  return (
    <>
      <dt>{label ?? def?.label ?? field} <Tip text={hint ?? def?.hint} /></dt>
      <dd className={empty ? 'empty' : ''}>
        {empty ? 'Empty' : text} {lookup?.definition && <Tip text={lookup.definition} />}
      </dd>
    </>
  );
}

const issuesBadge = (issues: string[] | undefined) =>
  issues?.length ? <span className="chk bad" data-tip={issues.join('\n')}>{issues.length} to fix</span> : <span className="chk ok">OK</span>;

const their = (info: TaskRef | null | undefined, ref: string) =>
  info ? `${info.code} – ${info.title}` : ref || 'their task: —';

function Details({ task, refs }: { task: Task; refs: Refs }) {
  const dir = task.direction ? `${refs.direction(task.direction)?.code} – ${refs.direction(task.direction)?.title}` : '';
  const dependsOn = task.partners.filter((p) => p.need).map((p) => `${p.work_group_code} (${p.need})`).join(', ');
  return (
    <>
      <section className="sec"><h4>1 · Describe the task</h4><dl className="kv">
        <Row label="Task ID" hint="Work group code + running number, created automatically." raw={<span className="mono">{task.code}</span>} />
        <Row field="work_group" raw={<><span className="tag wg">{task.work_group_code}</span> {refs.group(task.work_group)?.name}</>} />
        <Row field="title" value={task.title} />
        <Row field="description" raw={task.description ? <span className="prewrap">{task.description}</span> : undefined} />
        <Row field="priority" raw={<PriorityPill priority={task.priority} />} />
        <Row field="direction" value={dir} />
        <Row field="workstream" value={task.workstream} refs={refs} />
        <Row field="sub_objective" value={task.sub_objective} refs={refs} />
      </dl></section>
      <section className="sec"><h4>2 · Who it involves</h4><dl className="kv">
        <Row field="owner_role" value={task.owner_role} refs={refs} />
        <Row label="Partner groups" hint="Up to twenty groups that work with us on this task, each with its role. What we need from each one is on the Links tab."
          value={task.partners.map((p) => `${p.work_group_code} (${refs.value(p.role) || 'role not set'})`).join(', ')} />
        <Row label="Depends on" hint="Automatic, from the partners: what we need from each one." value={dependsOn} />
      </dl></section>
      <LinksSummary task={task} refs={refs} />
      <section className="sec"><h4>3 · Plan</h4><dl className="kv">
        <Row field="planned_start" value={fmtDate(task.planned_start)} />
        <Row field="planned_finish" value={fmtDate(task.planned_finish)} />
        <Row label="Duration" hint="Working days between start and finish, Friday and Saturday off." value={task.duration_days?.toString() ?? ''} />
        <Row label="Activities" hint="Automatic: the activities listed for this task." value={String(task.activity_count)} />
      </dl></section>
      <section className="sec"><h4>4 · Readiness</h4><dl className="kv">
        <Row field="status" raw={<StatusPill status={task.status} />} />
        <Row label="Check" hint="The automatic check. See the Check tab for each problem." raw={<CheckBadge summary={task.check_summary} />} />
        <dt>Last change</dt><dd>{fmtStamp(task.updated_at)} {task.updated_by_name && `by ${task.updated_by_name}`}</dd>
      </dl></section>
    </>
  );
}

/** Other groups' tasks that recorded this task as their partner's task (this task enables or supports them). */
function DependsOnThis({ refs, rows }: { refs: Refs; rows: PartnerLink[] | undefined }) {
  if (!rows) return <div className="skel" style={{ height: 40 }} />;
  if (!rows.length) return <Empty>No other group&apos;s task has named this one yet.</Empty>;
  return (
    <div className="list">
      {rows.map((p) => (
        <Link key={p.id} to={`/tasks/${p.task}`} className="li li4">
          <span className="mono acc">{p.task_ref.code}</span>
          <span>{p.need || <span className="dim">What they need: not filled in</span>}
            <span className="sub">{`${p.task_ref.title} · we ${(refs.value(p.role) || 'work with').toLowerCase()} them · ${refs.value(p.needed_when) || 'when: —'}`}</span>
          </span>
          <span className="tag wg">{p.task_ref.work_group_code}</span>
          <ApprovalBadge decision={p.review} note={p.review_note} />
        </Link>
      ))}
    </div>
  );
}

/**
 * The task's links, on the Details tab (1.41): each partner group with its role (Enable or Support), what we
 * need, when, their task and its leader's answer; then the other groups' tasks that depend on this one.
 */
function LinksSummary({ task, refs }: { task: Task; refs: Refs }) {
  const neededBy = useNeededBy(task.id);
  return (
    <section className="sec">
      <h4>Links with other groups <Tip text="The partner groups that enable or support this task, with their leader's answer, and the other groups' tasks that depend on it. Change them with Edit (step 2)." /></h4>
      <h5 className="links-h">{`Our partners (${task.partners.length})`}</h5>
      {task.partners.length ? (
        <div className="list">{task.partners.map((p) => (
          <div key={p.id} className="li li4"><PartnerLine p={p} refs={refs} />{issuesBadge(p.issues)}<ReviewCell row={p} kind="partner" group={p.work_group_code ?? ''} /></div>
        ))}</div>
      ) : <Empty>No partner groups: nobody else enables or supports this task.</Empty>}
      <h5 className="links-h">{`Tasks that depend on this one (${neededBy.data?.results.length ?? 0})`}</h5>
      <DependsOnThis refs={refs} rows={neededBy.data?.results} />
    </section>
  );
}

function Activities({ task, onAdd, onEdit }: { task: Task; onAdd: () => void; onEdit: (a: Activity) => void }) {
  const activities = useActivities(task.id);
  const actPage = useTablePage(activities.data ?? [], 50);
  const inPlan = task.status === 'in_master_plan';
  const { remove } = useResource('activities');
  const byId = new Map((activities.data ?? []).map((a) => [a.id, a]));
  return (
    <section className="sec">
      <div className="sech">
        <h4>Activities <Tip text="The detailed plan of a big task, once it is known: one row per activity, in order. The TMO adds them to the Master Plan under their task." /></h4>
        {task.access.can_edit && <button type="button" className="btn sm" onClick={onAdd}>+ Add activity</button>}
      </div>
      <ErrorText error={remove.error} />
      {activities.data?.length ? (<>
        <div className="tw"><table>
          <thead><tr><th>ID</th><th>Activity</th><th>Owner</th><th>Dates</th><th className="r">Days</th><th>Waits for</th>{inPlan && <th>Progress</th>}<th>Check</th><th /></tr></thead>
          <tbody>
            {actPage.rows.map((a) => (
              <tr key={a.id}>
                <td className="id">{a.code}</td>
                <td>{a.name}</td>
                <td className="nowrap">{a.owner_name || '—'}</td>
                <td className="mono small nowrap">{fmtDate(a.start_date)} → {fmtDate(a.finish_date)}</td>
                <td className="num r">{a.duration_days ?? ''}</td>
                <td className="mono small">{a.predecessors.map((p) => byId.get(p)?.code.slice(-3)).join(', ') || '—'}</td>
                {inPlan && <td><ProgressCell state={a.progress ?? 'not_started'} percent={a.progress_percent ?? 0} label={a.status_label} /></td>}
                <td>{issuesBadge(a.issues)}</td>
                <td className="r nowrap">{task.access.can_edit && (
                  <><button type="button" className="btn ghost sm" onClick={() => onEdit(a)}>Edit</button><ConfirmButton onConfirm={() => remove.mutate({ id: a.id, label: `${a.code} – ${a.name}` })} confirmTitle="Remove this activity?" subject={`${a.code} – ${a.name}`} /></>
                )}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
        {actPage.pager}</>
      ) : <Empty>No activities yet. List the activities of a big task here once they are known.</Empty>}
    </section>
  );
}

function PartnerLine({ p, refs }: { p: PartnerRow; refs: Refs }) {
  return (
    <>
      <span className="tag wg">{p.work_group_code}</span>
      <span>{p.need || <span className="dim">What we need: not filled in</span>}
        <span className="sub">{refs.value(p.role) || 'role not set'} · {refs.value(p.needed_when) || 'when: —'} · {their(p.their_task_info, p.their_task_ref)}{p.agreed ? ' · agreed both sides' : ''}</span>
        {p.rejected_task_ref && <span className="sub">{`${p.rejected_task_ref} was unlinked: ${p.work_group_code} rejected it`}</span>}
      </span>
    </>
  );
}

/** The other group's leader's answer on a link, and the decision buttons when the viewer is that leader. */
function ReviewCell({ row, kind, group }: { row: PartnerRow; kind: 'partner'; group: string }) {
  const decide = useDecide();
  const [target, setTarget] = useState<DecisionTarget | null>(null);
  if (!row.id || !row.review) return <span />;
  const pick = (k: Exclude<Decision, 'pending'>) =>
    k === 'approved'
      ? decide.mutate({ kind, id: row.id as number, body: { decision: 'approved' } })
      : setTarget({ kind, id: row.id as number, decision: k, subject: `${group}: ${row.need}` });
  return (
    <span className="review-cell">
      <ApprovalBadge decision={row.review} note={[row.review_note, row.review_date ? `Proposed date: ${fmtDate(row.review_date)}` : '', row.reviewed_by_name].filter(Boolean).join('\n')} />
      {row.can_review && (
        <DecisionButtons kinds={['approved', 'rejected']} current={row.review} onPick={pick} />
      )}
      {target && <DecisionDialog target={target} onClose={() => setTarget(null)} />}
    </span>
  );
}

/**
 * Where the task stands in the decisions: the work group leader's (once Ready to include), and the TMO's
 * reason when it sent the task back. The leader's buttons show while the task waits for them.
 */
function ApprovalBox({ task }: { task: Task }) {
  const decide = useDecide();
  const [target, setTarget] = useState<DecisionTarget | null>(null);
  const submitted = ['ready', 'leader_approved', 'in_master_plan'].includes(task.status);
  const decided = task.approval === 'rejected' || task.approval === 'clarification';
  if (!submitted && !decided && !task.tmo_note) return null;
  const pick = (k: Exclude<Decision, 'pending'>) =>
    k === 'approved'
      ? decide.mutate({ kind: 'task', id: task.id, body: { decision: 'approved' } })
      : setTarget({ kind: 'task', id: task.id, decision: k, subject: `${task.code} – ${task.title}` });
  return (
    <>
      {task.added_by_tmo && task.status === 'in_master_plan' ? (
        <div className="approval-box appr-bg-approved">
          <span className="ab-text">
            <b>Added by the TMO straight into the Master Plan</b>, without the work group leader’s review.
            {task.approval_by_name && <span className="t2"> · {task.approval_by_name}, {fmtStamp(task.approval_at)}</span>}
          </span>
        </div>
      ) : (submitted || decided) && (
        <div className={`approval-box appr-bg-${task.approval}`}>
          <ApprovalBadge decision={task.approval} />
          <span className="ab-text">
            {task.approval === 'pending' ? 'Submitted: waiting for the work group leader to approve it, or send it back.'
              : task.approval === 'approved' ? (task.status === 'leader_approved'
                ? 'Approved by the work group leader: waiting for the TMO to include it in the Master Plan.'
                : 'Approved by the work group leader.')
              : task.approval === 'rejected' ? 'Rejected by the work group leader: the Focal Point completes it and submits it again.'
              : 'The work group leader asks for clarification: the Focal Point completes it and submits it again.'}
            {task.approval_note && <b> “{task.approval_note}”</b>}
            {task.approval_by_name && <span className="t2"> · {task.approval_by_name}, {fmtStamp(task.approval_at)}</span>}
          </span>
          {task.access.can_approve && <DecisionButtons kinds={['approved', 'rejected']} current={task.approval} onPick={pick} />}
          <ErrorText error={decide.error} />
          {target && <DecisionDialog target={target} onClose={() => setTarget(null)} />}
        </div>
      )}
      {task.tmo_note && (task.status === 'draft' || task.status === 'needs_completion') && (
        <div className="approval-box appr-bg-clarification">
          <span className="appr-tag">TMO</span>
          <span className="ab-text">The TMO sent this task back to the group: <b>“{task.tmo_note}”</b>
            {task.tmo_by_name && <span className="t2"> · {task.tmo_by_name}, {fmtStamp(task.tmo_at)}</span>}</span>
        </div>
      )}
    </>
  );
}

function Links({ task, refs }: { task: Task; refs: Refs }) {
  const navigate = useNavigate();
  const neededBy = useNeededBy(task.id);
  const edit = task.access.can_edit;
  const goEdit = () => navigate(`/tasks/${task.id}/edit?section=1`);
  return (
    <>
      <section className="sec">
        <div className="sech"><h4>Partners · what we need from them <Tip text={`Up to ${MAX_ROWS} partner groups that enable or support this task: what we need from each one, when, and their task number agreed in the meeting (required to submit the task).`} /> <span className="cc">{task.partners.length} / {MAX_ROWS}</span></h4>
          {edit && <span className="sech-a">
            {task.partners.length > 0 && <button type="button" className="btn sm" onClick={goEdit}>Edit partners</button>}
            {task.partners.length < MAX_ROWS && <button type="button" className="btn sm" onClick={goEdit}>+ Add partner</button>}
          </span>}</div>
        {task.partners.length ? <div className="list">{task.partners.map((p) => (
          <div key={p.id} className="li li4"><PartnerLine p={p} refs={refs} />{issuesBadge(p.issues)}<ReviewCell row={p} kind="partner" group={p.work_group_code ?? ''} /></div>))}</div>
          : <Empty>No partner groups. Add one when another group works with us on this task.</Empty>}
      </section>
      <section className="sec">
        <div className="sech"><h4>Other groups&apos; tasks that depend on this one <Tip text="Tasks of other groups that named ours as their partner and recorded this task as their partner's task: this task enables or supports them." /></h4></div>
        <DependsOnThis refs={refs} rows={neededBy.data?.results} />
      </section>
    </>
  );
}

function Checks({ task }: { task: Task }) {
  return (
    <section className="sec">
      <h4>Automatic check</h4>
      {task.checks.length ? (
        <ul className="issues">{task.checks.map((c, i) => (
          <li key={i} className={c.level}><span className="cl">{c.label}</span><span>{c.message}</span></li>))}</ul>
      ) : <div className="empty ok">✓ OK. The task, its partners and activities are complete.</div>}
      <p className="hint">Red must be fixed. Amber is still to complete before the task can be Ready to include.</p>
    </section>
  );
}

/** Another work group's task as a team sees it: who owns it, when, and the partner rows it shares with the team. */
function SharedTaskView({ t, refs }: { t: SharedTask; refs: Refs }) {
  const { partners } = t.shared;
  return (
    <div className="stack">
      <div className="task-head panel shared-head">
        <div className="row">
          <span className="mono acc">{t.code}</span>
          <span className="tag wg">{t.work_group_code}</span>
          <StatusPill status={t.status} />
          <span className="chk warn">Shared view</span>
        </div>
        <h2>{t.title}</h2>
        {t.description && <p className="task-desc prewrap">{t.description}</p>}
        <div className="meta">
          {refs.group(t.work_group)?.name} · <span className="mono">{fmtDate(t.planned_start) || '?'} → {fmtDate(t.planned_finish) || '?'}</span>
        </div>
        <p className="hint shared-note">
          This task belongs to another work group. You see only what it has in common with your group: the partner
          rows between it and your group. Its other details and plan stay with its owners.
        </p>
      </div>
      <section className="sec">
        <h4>Partner needs with your group <Tip text="Partner rows: one side named the other as a partner and recorded what it needs." /></h4>
        {partners.length ? <div className="list">{partners.map((p) => (
          p.task === t.id ? (
            <div key={p.id} className="li"><PartnerLine p={p} refs={refs} /><span className="dim">needs your group</span></div>
          ) : (
            <Link key={p.id} to={`/tasks/${p.task}`} className="li"><span className="mono acc">{p.task_ref.code}</span>
              <span>{p.need}<span className="sub">{p.task_ref.title}</span></span><span className="dim">your task needs it</span></Link>
          )))}</div> : <Empty>No partner rows with your group.</Empty>}
      </section>
    </div>
  );
}

export default function TaskPage() {
  const { id } = useParams();
  const taskId = Number(id);
  const task = useTask(taskId);
  const refs = useRefs();
  const navigate = useNavigate();
  const transition = useTransition();
  const confirm = useConfirm();
  const confirmWithReason = useConfirmWithReason();
  // Every step that hands the task on, takes it back or sends it back is confirmed first.
  const move = async (s: Status) => {
    const subject = <p className="confirm-subject">{t.code} – {t.title}</p>;
    if ((t.status === 'leader_approved' || t.status === 'in_master_plan') && s === 'needs_completion') {
      const note = await confirmWithReason({
        title: t.status === 'in_master_plan' ? 'Unlock this task and send it back to its group?' : 'Send this task back to its group?',
        message: <>{subject}<p>{t.status === 'in_master_plan' ? 'It leaves the Master Plan and is unlocked for its group.' : 'It does not enter the Master Plan.'} The Focal Point completes it and submits it again, and the leader decides again.</p></>,
        confirmLabel: 'Send back',
        reason: { label: 'What the group must complete', required: true, placeholder: 'For example: add the HCM partner\'s task number' },
      });
      if (note === null) return;
      transition.mutate({ id: t.id, status: s, note });
      return;
    }
    const ask =
      s === 'ready' ? { title: 'Submit this task to the leader?', body: 'The work group leader approves it or sends it back. It can no longer be edited, but you can withdraw it to Draft until the leader decides.', label: 'Submit', tone: 'primary' as const }
      : s === 'in_master_plan' ? { title: 'Include this task in the Master Plan?', body: 'It joins the consolidated plan and is locked for its group.', label: 'Include', tone: 'primary' as const }
      : t.status === 'ready' && s === 'draft' ? { title: 'Withdraw this task?', body: 'It goes back to Draft and leaves the leader\'s list until it is submitted again.', label: 'Withdraw', tone: 'danger' as const }
      : null;
    if (ask && !(await confirm({ title: ask.title, message: <>{subject}<p>{ask.body}</p></>, confirmLabel: ask.label, tone: ask.tone }))) return;
    transition.mutate({ id: t.id, status: s });
  };
  const deleteTask = async () => {
    const n = t.activity_count;
    const reason = await confirmWithReason({
      title: 'Delete this task?',
      message: <><p className="confirm-subject">{t.code} – {t.title}</p><p>{n ? `Its ${n} ${n === 1 ? 'activity is' : 'activities are'} deleted with it, with its partner rows.` : 'Its partner rows are deleted with it.'} This cannot be undone.</p></>,
      confirmLabel: 'Delete the task',
      reason: { label: 'Reason for deleting', placeholder: 'For example: merged into another task' },
    });
    if (reason === null) return;
    remove.mutate({ id: t.id, reason, label: `${t.code} – ${t.title}` }, { onSuccess: () => navigate('/register') });
  };
  const { remove } = useResource('tasks');
  const [params, setParams] = useSearchParams();
  const asked = params.get('tab');
  const [tab, setTab] = useState<'details' | 'activities' | 'links' | 'check' | 'progress' | 'extra'>(
    asked === 'activities' || asked === 'links' || asked === 'check' || asked === 'progress' || asked === 'extra' ? asked : 'details',
  );
  // 1.50: the TMO's additional fields (their count is on the tab).
  const canExtra = !isShared(task.data) && !!task.data?.access.can_extra_fields;
  const extra = useExtraFields(task.data?.id ?? 0, canExtra);
  // A task in the Master Plan opens on its first tab, Activities progress (1.44), unless a tab is asked for.
  const inPlanNow = !isShared(task.data) && task.data?.status === 'in_master_plan';
  const opened = useRef<number | null>(null);
  useEffect(() => {
    if (!task.data || opened.current === task.data.id) return;
    opened.current = task.data.id;
    if (inPlanNow && !asked) setTab('progress');
  }, [task.data, inPlanNow, asked]);
  // Opened from the action centre (?act=<kind>): the tab it asks for, and the hint at the top.
  useEffect(() => {
    if (asked === 'activities' || asked === 'links' || asked === 'check' || asked === 'progress' || asked === 'extra') setTab(asked);
  }, [asked]);
  const actParam = params.get('act');
  const act = actParam && actParam in ACTION ? (actParam as keyof typeof ACTION) : null;
  const clearAct = () => setParams((p) => { p.delete('act'); return p; }, { replace: true });
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Activity | null>(null);

  if (task.error instanceof ApiError && task.error.status === 404) {
    return <Empty>This task is not available to you. It belongs to another work group and is not linked to yours.</Empty>;
  }
  if (task.error) return <ErrorText error={task.error} />;
  if (!task.data || !refs.ready) return <Loading />;
  if (isShared(task.data)) return <SharedTaskView t={task.data} refs={refs} />;
  const t = task.data;
  // 1.44: for a task in the Master Plan, its activities' progress comes first.
  const tabs = [
    ...(t.status === 'in_master_plan' ? [['progress', `Activities progress (${t.progress_percent ?? 0}%)`] as const] : []),
    ['details', 'Details'],
    ['activities', `Activities (${t.activity_count})`],
    ['links', `Links (${t.partners.length})`],
    ['check', `Check (${t.checks.length})`],
    ...(canExtra ? [['extra', `Additional fields (${extra.data?.fields.length ?? 0})`] as const] : []),
  ] as const;

  // Whether the action the hint asks for is still open on this task.
  const actOpen = act === 'decide' ? t.status === 'ready' && t.access.can_approve
    : act === 'include' ? t.status === 'leader_approved' && t.access.transitions.includes('in_master_plan')
    : act ? t.status === 'draft' || t.status === 'needs_completion' : false;
  const actNote = act === 'returned_tmo' ? [t.tmo_note, t.tmo_by_name] : act === 'returned_leader' || act === 'include' ? [t.approval_note, t.approval_by_name] : [];

  return (
    <div className="stack">
      <BackToRegister />
      {act && (actOpen
        ? <ActionCallout kind={act} note={actNote[0] || undefined} by={actNote[1] || undefined} onClose={clearAct} />
        : <div className="act-callout tone-done" role="note"><span className="ac-ico">✓</span><div className="act-text"><span className="act-label"><b>Already done</b></span><span>Nothing more waits for you on this task. It has left your list of actions.</span></div><button type="button" className="ac-close" onClick={clearAct} aria-label="Hide this hint">✕</button></div>)}
      <div className="task-head panel" data-act={act && actOpen ? act : undefined}>
        <div className="row">
          <span className="mono acc">{t.code}</span>
          <span className="tag wg">{t.work_group_code}</span>
          <StatusPill status={t.status} />
          <PriorityPill priority={t.priority} />
          <CheckBadge summary={t.check_summary} />
          {t.added_by_tmo && <span className="tag tmo-added" data-tip="Added by the TMO straight into the Master Plan, without the leader's review">Added by the TMO</span>}
          <span className="spacer" />
          {t.access.transitions.map((s) => (
            <button key={s} type="button" className={`btn sm ${s === 'in_master_plan' || s === 'ready' ? 'pri' : ''}`}
              onClick={() => void move(s)} disabled={transition.isPending}>
              {moveLabel(t.status, s)}
            </button>
          ))}
          {t.access.can_edit && <button type="button" className="btn sm edit-btn" onClick={() => navigate(`/tasks/${t.id}/edit`)}>Edit</button>}
          {t.access.can_delete && <button type="button" className="btn sm ghost danger-text" onClick={() => void deleteTask()}>Delete</button>}
        </div>
        <h2>{t.title}</h2>
        {t.description && <p className="task-desc prewrap">{t.description}</p>}
        {t.created_from_info && (
          <p className="from-link small" role="note">
            Created when {t.work_group_code}&apos;s leader approved the link from{' '}
            <Link className="id" to={`/tasks/${t.created_from_info.id}`}>{t.created_from_info.code}</Link> ({t.created_from_info.work_group_code}).
          </p>
        )}
        <div className="meta">
          {refs.value(t.owner_role) || 'Owner role not set'} · <span className="mono">{fmtDate(t.planned_start) || '?'} → {fmtDate(t.planned_finish) || '?'}</span>
          {t.partners.length > 0 && <> · Partners {t.partners.map((p) => p.work_group_code).join(', ')}</>}
          {t.status === 'in_master_plan' && t.progress && <> · <Link to={`/tasks/${t.id}?tab=progress`} onClick={() => setTab('progress')}>Progress: {t.status_label || (t.progress === 'not_started' ? 'Not started' : t.progress === 'completed' ? 'Completed' : 'In progress')}, {t.progress_percent ?? 0}%</Link></>}
        </div>
        {t.access.locked && (
          <div className={`lock-note lock-${t.access.locked}`} role="note">
            <span className="lock-ico" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></svg>
            </span>
            <span>
              {t.access.locked === 'started'
                ? <><b>Locked: work has started.</b> The task is {t.progress === 'completed' ? 'completed' : 'in progress'}; only an administrator can change its details. Its activities’ progress is updated on the Activities progress tab.</>
                : <><b>Locked: in the Master Plan.</b> Its group can no longer change its details; it updates its activities’ progress on the Activities progress tab. Only the TMO can unlock it and send it back to the group.</>}
            </span>
          </div>
        )}
        <ApprovalBox task={t} />
        <div className="wf-box"><StatusWorkflow taskId={t.id} status={t.status} /></div>
        <ErrorText error={transition.error || remove.error} />
        <div className="tabs" role="tablist">
          {tabs.map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{label}</button>
          ))}
        </div>
      </div>
      {tab === 'details' && <Details task={t} refs={refs} />}
      {tab === 'activities' && <Activities task={t} onAdd={() => setAdding(true)} onEdit={setEditing} />}
      {tab === 'links' && <Links task={t} refs={refs} />}
      {tab === 'check' && <Checks task={t} />}
      {tab === 'progress' && t.status === 'in_master_plan' && <TaskProgress task={t} />}
      {tab === 'extra' && canExtra && <ExtraFields taskId={t.id} />}
      {adding && <ActivityForm task={t} onClose={() => setAdding(false)} />}
      {editing && <ActivityForm task={t} activity={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
