import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { useDecide, useGovernance } from '../api/queries';
import type { ApprovalLink, Decision, GovernanceDirect, GovernanceLink, Status } from '../api/types';
import DecisionDialog, { DecisionButtons, type DecisionTarget } from '../components/DecisionDialog';
import { DelegationBox } from '../components/Delegation';
import { useScope } from '../components/WorkGroupScope';
import { ApprovalBadge, CheckBadge, ClearFilters, Empty, ErrorText, Panel, StatusPill, Tip, useTablePage, Unlinked } from '../components/ui';
import Waiting from '../components/Waiting';
import { DECISION_LABEL } from '../lib/fields';
import { fmtDate, fmtStamp } from '../lib/format';

type Tab = 'direct' | 'links' | 'deps';
// Leaders approve or reject (1.20); "clarification" and "new timeline" stay as filters while older decisions have them.
const FILTERS: (Decision | 'all')[] = ['all', 'pending', 'approved', 'rejected', 'clarification', 'timeline'];
const LEGACY: Decision[] = ['clarification', 'timeline'];

function counts<T>(rows: T[], key: (r: T) => Decision) {
  const c: Record<Decision, number> = { pending: 0, approved: 0, clarification: 0, timeline: 0, rejected: 0 };
  rows.forEach((r) => (c[key(r)] += 1));
  return c;
}

/**
 * Governance: the work group leader's desk. Tab 1, the group's tasks the Focal Point submitted (Ready to
 * include): approve (→ Leader Approved, for the TMO), or reject (→ Needs completion).
 * Tab 2, every link other groups recorded with the group: what they need from it (partner rows) and
 * as an Enable or Support partner, to approve or reject.
 * Tab 3 (1.40), what the group's own tasks depend on: their links with other groups, approved or still
 * pending, and for how long; past the TMO escalation days a pending one is flagged.
 */
export default function GovernancePage() {
  const { wg } = useScope();
  const [params, setParams] = useSearchParams();
  const tab: Tab = params.get('tab') === 'links' ? 'links' : params.get('tab') === 'deps' ? 'deps' : 'direct';
  const setTab = (t: Tab) => setParams(t === 'direct' ? {} : { tab: t }, { replace: true });
  // Opened from the action centre (?link=partner-12): that row is shown, scrolled to and highlighted.
  const focusLink = params.get('link');
  const [filter, setFilter] = useState<Decision | 'all'>('pending');
  const [taskType, setTaskType] = useState('');
  const [target, setTarget] = useState<DecisionTarget | null>(null);
  const desk = useGovernance(wg);
  const decide = useDecide();
  const d = desk.data;

  const direct = useMemo(() => (d?.direct ?? []).filter((t) => !taskType || t.owner_role === taskType), [d, taskType]);
  const links = useMemo(
    () => (d?.links ?? []).filter((l) => (filter === 'all' || l.review === filter) && (!taskType || l.owner_role === taskType)),
    [d, filter, taskType],
  );
  const linkSummary = (l: GovernanceLink) =>
    `${l.kind === 'partner' ? `${l.from_group} needs from ${l.group}` : `${l.from_group} delivers to ${l.group}`}: ${l.what || '—'} · ${l.needed_when || 'when not set'}`;
  useEffect(() => {
    if (!focusLink || !d) return;
    const row = document.getElementById(`link-${focusLink}`);
    if (row) row.scrollIntoView({ block: 'center', behavior: 'smooth' });
    else if (filter !== 'all') setFilter('all');
  }, [focusLink, d, filter]);
  const cDirect = counts(d?.direct ?? [], (t) => t.approval);
  const cLinks = counts(d?.links ?? [], (l) => l.review);
  const cDeps = counts(d?.dependencies ?? [], (l) => l.review);
  const c = tab === 'direct' ? cDirect : tab === 'deps' ? cDeps : cLinks;
  const limit = d?.escalation_days ?? 5;
  const deps = (d?.dependencies ?? []).filter((l) => filter === 'all' || l.review === filter);
  const depsLate = (d?.dependencies ?? []).filter((l) => l.escalated).length;
  const depsPage = useTablePage(deps);
  const directPage = useTablePage(direct);
  const linksPage = useTablePage(links);
  const depText = (l: ApprovalLink) => (l.kind === 'partner' ? `We need from ${l.group}` : `We deliver to ${l.group}`);
  const groups = d?.groups ?? [];

  const approve = (kind: DecisionTarget['kind'], id: number) => decide.mutate({ kind, id, body: { decision: 'approved' } });
  const pickTask = (t: GovernanceDirect) => (k: Exclude<Decision, 'pending'>) =>
    k === 'approved' ? approve('task', t.id) : setTarget({ kind: 'task', id: t.id, decision: k, subject: `${t.code} – ${t.title}` });
  const pickLink = (l: GovernanceLink) => (k: Exclude<Decision, 'pending'>) =>
    k === 'approved'
      ? approve(l.kind, l.id)
      : setTarget({
          kind: l.kind,
          id: l.id,
          decision: k,
          subject: `${l.task_code} – ${l.task_title}`,
          current: linkSummary(l),
        });

  return (
    <>
      <Panel
        title={groups.length === 1 ? `Leader approvals · ${groups[0].code} – ${groups[0].name}` : 'Leader approvals'}
        tip="Each work group has a Team Leader role (for example HCM Team Leader), with full control of the group. The leader decides on the group's tasks the Focal Point submitted (Ready to include): approved tasks go to the TMO for the Master Plan, rejected ones go back to the Focal Point. The leader also decides on other groups' tasks that involve the group: approve or reject, with a reason when needed."
      >
        <p className="intro">
          {groups.length === 1 && groups[0].leader ? <>Leader: <b>{groups[0].leader}</b>. </> : null}
          Approve what is valid; reject (with a reason when needed) what does not involve your group,
          with a short note. Every task of your group comes here once its Focal Point submits it: approved tasks go to the TMO
          for the Master Plan; rejected ones go back to the Focal Point as Needs completion.
        </p>
        <DelegationBox groups={groups} />
        {groups.length > 1 && (
          <div className="gov-leaders">
            {groups.map((g) => <span key={g.id} className="tag">{g.code} · {g.leader || <i className="t2">no leader yet</i>}</span>)}
          </div>
        )}
        <div className="view-tabs" role="tablist" aria-label="Governance">
          <button type="button" role="tab" aria-selected={tab === 'direct'} className={tab === 'direct' ? 'on' : ''} onClick={() => setTab('direct')}>
            Our tasks to approve {cDirect.pending > 0 && <b className="count">{cDirect.pending}</b>}
          </button>
          <button type="button" role="tab" aria-selected={tab === 'links'} className={tab === 'links' ? 'on' : ''} onClick={() => setTab('links')}>
            Other groups&apos; tasks with us {cLinks.pending > 0 && <b className="count">{cLinks.pending}</b>}
          </button>
          <button type="button" role="tab" aria-selected={tab === 'deps'} className={tab === 'deps' ? 'on' : ''} onClick={() => setTab('deps')}>
            What our tasks depend on {cDeps.pending > 0 && <b className={`count${depsLate ? ' esc' : ''}`} data-tip={depsLate ? `${depsLate} escalated` : undefined}>{cDeps.pending}</b>}
          </button>
        </div>
        {tab !== 'deps' && (
          <div className="filters gov-type">
            <select aria-label={tab === 'links' ? 'Their task type' : 'Task type'} value={taskType} onChange={(e) => setTaskType(e.target.value)}>
              <option value="">Direct, Enable and Support tasks</option>
              <option value="Direct">Direct tasks</option>
              <option value="Enable">Enable tasks</option>
              <option value="Support">Support tasks</option>
            </select>
            <ClearFilters active={!!taskType} onClear={() => setTaskType('')} />
            <Link className="btn sm" to="/work-map" data-tip="Work Map: these requests beside your own work, on one timeline">See them beside our own work</Link>
          </div>
        )}
        {tab !== 'direct' && <div className="gov-filter seg" role="group" aria-label="Decision">
          {FILTERS.filter((f) => !LEGACY.includes(f as Decision) || c[f as Decision] > 0).map((f) => (
            <button key={f} type="button" className={filter === f ? 'on' : ''} aria-pressed={filter === f} onClick={() => setFilter(f)}>
              {f === 'all' ? 'All' : DECISION_LABEL[f]} <span className="n">{f === 'all' ? (tab === 'deps' ? d?.dependencies?.length ?? 0 : d?.links.length ?? 0) : c[f]}</span>
            </button>
          ))}
        </div>}
        {tab === 'deps' && (
          <p className="t2 small gov-deps-note">
            {`The links our tasks recorded with other groups and their leaders' answers. A pending one waits from the later of the link being added or changed and our task being submitted; after ${limit} working days it is escalated to the TMO.`}
          </p>
        )}
        <ErrorText error={desk.error || decide.error} />
        {!d ? <div className="skel" style={{ height: 220 }} /> : tab === 'deps' ? (<>
          <div className="tw fade-swap" key={`p-${filter}`}>
            <table>
              <thead>
                <tr>
                  <th>Our task</th>
                  <th>Depends on</th>
                  <th>What</th>
                  <th>Their task <Tip text="Their task number agreed with that group, and where it stands." /></th>
                  <th>Their leader&apos;s answer</th>
                  <th>Waiting</th>
                </tr>
              </thead>
              <tbody>
                {depsPage.rows.map((l) => (
                  <tr key={`${l.kind}-${l.id}`} className={l.escalated ? 'apv-row-late' : undefined}>
                    <td className="wide-cell"><Link className="id" to={`/tasks/${l.task}`}>{l.task_code}</Link> <span className="t1">{l.task_title}</span><div><StatusPill status={l.task_status} /></div></td>
                    <td className="nowrap"><span className={`dir dir-${l.kind}`}>{depText(l)}</span><div className="t2">{l.group_leader ? `Leader: ${l.group_leader}` : 'No leader yet'}</div></td>
                    <td className="wide-cell">{l.what || <span className="t2">Not filled in yet</span>}</td>
                    <td className="nowrap">{l.their_task ? <Link className="id" to={`/tasks/${l.their_task}`}>{l.their_task_ref}</Link> : <span className="id">{l.their_task_ref || '—'}</span>}{l.their_task_status && <div><StatusPill status={l.their_task_status as Status} /></div>}</td>
                    <td>
                      <ApprovalBadge decision={l.review} note={l.review_note} />
                      {l.review_note && <div className="t2 note">{l.review_note}</div>}
                      {l.reviewed_by_name && <div className="t2">{l.reviewed_by_name} · {fmtStamp(l.reviewed_at)}</div>}
                    </td>
                    <td>{l.waiting_since ? <Waiting days={l.waiting_days} since={l.waiting_since} limit={limit} escalated={l.escalated} /> : <span className="t2 small">{l.review !== 'pending' ? 'Answered' : 'Our task is not submitted yet'}</span>}</td>
                  </tr>
                ))}
                {!deps.length && <tr><td colSpan={6}><Empty>{filter === 'all' ? 'Our tasks have no links with other groups.' : `No link of ours marked “${DECISION_LABEL[filter as Decision]}”.`}</Empty></td></tr>}
              </tbody>
            </table>
          </div>
          {depsPage.pager}</>
        ) : tab === 'direct' ? (<>
          <div className="tw fade-swap" key={`d-${taskType}`}>
            <table>
              <thead>
                <tr>
                  <th>Task ID</th>
                  <th>Task</th>
                  <th>Type</th>
                  {groups.length > 1 && <th>Group</th>}
                  <th>Planned</th>
                  <th>Check <Tip text="The automatic check of the task. A task whose check is not OK can be approved, but the TMO cannot include it until it is fixed." /></th>
                  <th>Waiting <Tip text={`Working days since the Focal Point submitted the task. After ${limit} working days it is escalated to the TMO.`} /></th>
                  <th className="r">Decide <Tip text="Approve: Leader Approved, for the TMO. Reject: back to the Focal Point as Needs completion, with your reason if you give one." /></th>
                </tr>
              </thead>
              <tbody>
                {directPage.rows.map((t) => (
                  <tr key={t.id}>
                    <td className="id"><Link to={`/tasks/${t.id}`}>{t.code}</Link></td>
                    <td className="wide-cell"><div className="t1">{t.title}</div><div className="t2">{t.direction_code || 'No direction yet'}</div></td>
                    <td>{t.owner_role ? <span className={`tag own-${t.owner_role.toLowerCase()}`}>{t.owner_role}</span> : <span className="t2">—</span>}</td>
                    {groups.length > 1 && <td><span className="tag wg">{t.work_group_code}</span></td>}
                    <td className="mono nowrap small">{fmtDate(t.planned_start)}{t.planned_finish ? ` → ${fmtDate(t.planned_finish)}` : ''}</td>
                    <td>{t.check_summary ? <CheckBadge summary={t.check_summary} /> : null}</td>
                    <td><Waiting days={t.waiting_days ?? 0} since={t.waiting_since} limit={limit} escalated={!!t.escalated} /></td>
                    <td className="r nowrap">
                      {t.can_decide
                        ? <DecisionButtons kinds={['approved', 'rejected']} current={t.approval} onPick={pickTask(t)} />
                        : <span className="t2">{t.work_group_code} leader decides</span>}
                    </td>
                  </tr>
                ))}
                {!direct.length && <tr><td colSpan={8}><Empty>No task waits for the leader. Tasks come here when their Focal Point submits them (Ready to include).</Empty></td></tr>}
              </tbody>
            </table>
          </div>
          {directPage.pager}</>
        ) : (<>
          <div className="tw fade-swap" key={`l-${filter}`}>
            <table>
              <thead>
                <tr>
                  <th>Link <Tip text="They need from us: another group named ours as a partner. They deliver to us: another group's Enable / Support task contributes to ours." /></th>
                  <th>Their task <Tip text="The other group's task: a Direct task that names your group as a partner, or an Enable / Support task that contributes to your group." /></th>
                  <th>What</th>
                  <th>When</th>
                  <th>Our task <Tip text="The task number of ours they recorded." /></th>
                  <th>Leader review</th>
                  <th>Waiting</th>
                  <th className="r">Decide</th>
                </tr>
              </thead>
              <tbody>
                {linksPage.rows.map((l) => (
                  <tr key={`${l.kind}-${l.id}`} id={`link-${l.kind}-${l.id}`} className={focusLink === `${l.kind}-${l.id}` ? 'act-row' : undefined}>
                    <td className="nowrap">
                      <span className={`dir dir-${l.kind}`}>{l.kind === 'partner' ? 'They need from us' : 'They deliver to us'}</span>
                      <div className="t2">{l.from_group} → {l.group}{l.role ? ` · ${l.role}` : ''}</div>
                    </td>
                    <td className="wide-cell">
                      <Link className="id" to={`/tasks/${l.task}`}>{l.task_code}</Link>
                      {l.owner_role && <span className={`tag own-${l.owner_role.toLowerCase()}`}>{l.owner_role}</span>}
                      <div className="t2">{l.task_title}</div>
                    </td>
                    <td className="wide-cell">{l.what || <span className="t2">Not filled in yet</span>}</td>
                    <td className="nowrap">{l.needed_when || '—'}<div className="t2 mono">{fmtDate(l.planned_start)}{l.planned_finish ? ` → ${fmtDate(l.planned_finish)}` : ''}</div></td>
                    <td className="id nowrap">{l.their_task_ref || (l.rejected_task_ref ? <Unlinked code={l.rejected_task_ref} /> : <span className="t2">—</span>)}</td>
                    <td>
                      <ApprovalBadge decision={l.review} note={l.review_note} />
                      {l.review_date && <div className="t2">{l.review === 'rejected' ? 'Can do it from' : 'Proposed'}: {fmtDate(l.review_date)}</div>}
                      {l.review_note && <div className="t2 note">{l.review_note}</div>}
                      {l.reviewed_by_name && <div className="t2">{l.reviewed_by_name} · {fmtStamp(l.reviewed_at)}</div>}
                    </td>
                    <td>{l.waiting_since ? <Waiting days={l.waiting_days ?? 0} since={l.waiting_since} limit={limit} escalated={!!l.escalated} /> : <span className="t2 small">{l.review === 'pending' ? 'Task not submitted yet' : '—'}</span>}</td>
                    <td className="r nowrap">
                      {l.can_review
                        ? <DecisionButtons kinds={['approved', 'rejected']} current={l.review} onPick={pickLink(l)} />
                        : <span className="t2">{l.group} leader decides</span>}
                    </td>
                  </tr>
                ))}
                {!links.length && <tr><td colSpan={8}><Empty>{filter === 'all' ? 'No link with other groups yet.' : `No link marked “${DECISION_LABEL[filter as Decision]}”.`}</Empty></td></tr>}
              </tbody>
            </table>
          </div>
          {linksPage.pager}</>
        )}
      </Panel>
      {target && <DecisionDialog target={target} onClose={() => setTarget(null)} />}
    </>
  );
}
