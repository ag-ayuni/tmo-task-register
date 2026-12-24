import { useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import { useAddressParams } from '../lib/addressParams';
import { useAuth } from '../auth/AuthContext';
import { useApprovals } from '../api/queries';
import { downloadFile } from '../api/client';
import type { ApprovalLink, ApprovalTask, LateTask, Priority, Status } from '../api/types';
import { HBars, Legend } from '../components/charts';
import PriorityPill from '../components/PriorityPill';
import Waiting from '../components/Waiting';
import { useScope } from '../components/WorkGroupScope';
import { CheckBadge, ClearFilters, Empty, ErrorText, Kpi, Loading, Panel, StatusPill, useTablePage } from '../components/ui';
import { fmtDate } from '../lib/format';
import { useEntrance } from '../lib/motion';
import { ProgressCell } from '../components/TaskProgress';
import { reasonOf, toast } from '../components/Toasts';

/**
 * TMO Escalation (1.40, the TMO, administrators and viewers): every leader decision still to come.
 * A task set to Ready to include waits for its own group's leader; a link (what a task needs from another
 * group, or delivers to it) waits for the other group's leader. Past the TMO escalation days (System
 * settings, working days) a decision moves to the escalation zone, so the TMO can chase that leader.
 */

type Item =
  | { kind: 'leader'; key: string; days: number; escalated: boolean; group: string; leader: string; row: ApprovalTask }
  | { kind: 'link'; key: string; days: number; escalated: boolean; group: string; leader: string; row: ApprovalLink };

const ON_TIME = 'var(--accent)';
const LATE = 'var(--bad)';

const PRIORITIES: Priority[] = ['critical', 'high', 'medium', 'low'];
const PRIORITY_LABEL: Record<Priority, string> = { critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low' };
/** The page's filters (1.42): kept in the address so a filtered view can be shared, and sent with the Excel export. */
const FILTER_KEYS = ['q', 'decides', 'owner', 'priority', 'waiting', 'min_days'] as const;
type FilterKey = (typeof FILTER_KEYS)[number];

const linkText = (l: ApprovalLink) =>
  l.kind === 'partner' ? `${l.from_group} needs from ${l.group}` : `${l.from_group} delivers to ${l.group}`;

export default function ApprovalsPage() {
  const { me } = useAuth();
  const { wg } = useScope();
  const q = useApprovals(wg);
  const root = useRef<HTMLDivElement>(null);
  const [tab, setTab] = useState<'leader' | 'links'>('leader');
  const [params, setParams] = useAddressParams();
  const f = Object.fromEntries(FILTER_KEYS.map((k) => [k, params.get(k) ?? ''])) as Record<FilterKey, string>;
  const setF = (k: FilterKey, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next);
  };
  const clear = () => {
    const next = new URLSearchParams(params);
    FILTER_KEYS.forEach((k) => next.delete(k));
    setParams(next);
  };
  const filtering = FILTER_KEYS.some((k) => f[k]);
  const [exporting, setExporting] = useState('');
  const [exportError, setExportError] = useState<unknown>(null);
  useEntrance(root, wg, !!q.data);

  const all = useMemo<Item[]>(() => {
    const d = q.data;
    if (!d) return [];
    return [
      ...d.leader.map((r): Item => ({ kind: 'leader', key: `t-${r.id}`, days: r.waiting_days, escalated: r.escalated, group: r.work_group_code, leader: r.leader, row: r })),
      ...d.links.map((r): Item => ({ kind: 'link', key: `${r.kind}-${r.id}`, days: r.waiting_days, escalated: r.escalated, group: r.group, leader: r.group_leader, row: r })),
    ].sort((a, b) => b.days - a.days);
  }, [q.data]);

  // The same rules as the server's export filters (apps/register/approvals.py, keep()).
  const needle = f.q.trim().toLowerCase();
  const minDays = Number(f.min_days) || 0;
  const items = all.filter((i) => {
    const r = i.row;
    const owner = i.kind === 'leader' ? i.row.work_group_code : i.row.from_group;
    const text = (i.kind === 'leader'
      ? [i.row.code, i.row.title, i.row.work_group_code, i.row.leader, i.row.owner_role]
      : [i.row.task_code, i.row.task_title, i.row.what, i.row.their_task_ref, i.row.from_group, i.row.group, i.row.group_leader, i.row.role]
    ).join(' ').toLowerCase();
    return (!needle || text.includes(needle)) && (!f.decides || i.group === f.decides) && (!f.owner || owner === f.owner)
      && (!f.priority || r.priority === f.priority) && (f.waiting !== 'escalated' || i.escalated) && (f.waiting !== 'on_time' || !i.escalated)
      && (!minDays || i.days >= minDays);
  });
  const late = items.filter((i) => i.escalated);
  const zone = useTablePage(late, 50);
  const shown = items.filter((i) => (tab === 'leader' ? i.kind === 'leader' : i.kind === 'link'));
  const table = useTablePage(shown, 50);
  // 1.46: Master Plan tasks late against their plan, for the groups this person sees (filters: search, groups).
  const lateTasks = (q.data?.late ?? []).filter((r: LateTask) => (!needle || `${r.code} ${r.title} ${r.work_group_code} ${r.leader}`.toLowerCase().includes(needle))
    && (!f.owner || r.work_group_code === f.owner) && (!f.priority || r.priority === f.priority) && (!minDays || r.days_late >= minDays));
  const latePage = useTablePage(lateTasks, 50);
  const isTmo = !!(me?.permissions.tmo || me?.permissions.admin || me?.permissions.view_all);

  const exportTo = async (table: 'leader' | 'links' | 'escalated' | 'all') => {
    setExporting(table);
    setExportError(null);
    try {
      const qs = new URLSearchParams({ table });
      if (wg) qs.set('work_group', String(wg));
      FILTER_KEYS.forEach((k) => { if (f[k]) qs.set(k, f[k]); });
      const name = await downloadFile(`/api/tasks/approvals/export/?${qs.toString()}`, `approvals-${table}.xlsx`);
      toast(`${name} is in your downloads folder.`, 'Excel file downloaded');
    } catch (e) {
      setExportError(e);
      toast.error(reasonOf(e), 'Excel file not downloaded');
    } finally {
      setExporting('');
    }
  };
  const exportButton = (table: 'leader' | 'links' | 'escalated' | 'all', label = 'Export to Excel') => (
    <button type="button" className="btn sm" onClick={() => void exportTo(table)} disabled={!!exporting}
      data-tip={filtering ? 'Download this table as an Excel file, with the filters applied' : 'Download this table as an Excel file, to share it'}>{exporting === table ? 'Preparing…' : label}</button>
  );

  if (q.error) return <ErrorText error={q.error} />;
  if (!q.data) return <Loading />;
  const d = q.data;
  const limit = d.escalation_days;

  // Who has to decide: the group whose leader the decision waits for.
  const groups = [...new Set(items.map((i) => i.group))].filter(Boolean).sort();
  const allDeciding = [...new Set(all.map((i) => i.group))].filter(Boolean).sort();
  const allOwners = [...new Set(all.map((i) => (i.kind === 'leader' ? i.row.work_group_code : i.row.from_group)))].filter(Boolean).sort();
  const byGroup = groups.map((g) => {
    const mine = items.filter((i) => i.group === g);
    const lateN = mine.filter((i) => i.escalated).length;
    return {
      key: g,
      label: <><b className="mono">{g}</b> <span className="t2 small">{mine[0]?.leader || 'no leader yet'}</span></>,
      count: mine.length,
      parts: [
        { value: mine.length - lateN, color: ON_TIME, tip: `${g}: ${mine.length - lateN} within ${limit} working days` },
        { value: lateN, color: LATE, tip: `${g}: ${lateN} escalated` },
      ],
    };
  }).sort((a, b) => b.parts[1].value - a.parts[1].value || b.count - a.count);
  const leaderN = items.filter((i) => i.kind === 'leader').length;
  const linkN = items.length - leaderN;

  return (
    <div className="stack" ref={root}>
      <p className="intro">
        {isTmo
          ? <>Every leader decision still waiting, and every Master Plan task late against its plan. </>
          : <>What waits on your work group and has to move as soon as possible: its decisions waiting for a leader, and its Master Plan tasks that are late. The TMO sees the same list. </>}
        A decision that has waited more than <b>{`${limit} working day${limit === 1 ? '' : 's'}`}</b> is escalated to the TMO.
        {me?.permissions.admin && <> Change it in <Link to="/settings">System settings › TMO escalation</Link>.</>}
      </p>
      <div className="apv-export">{exportButton('all', filtering ? 'Export everything shown to Excel' : 'Export everything to Excel')}</div>
      <ErrorText error={exportError} />

      <div className="filters" role="group" aria-label="Filter the page">
        <input type="search" placeholder="Search task, what is needed, their task, group or leader" value={f.q} onChange={(e) => setF('q', e.target.value)} aria-label="Search" />
        <select value={f.decides} onChange={(e) => setF('decides', e.target.value)} aria-label="Deciding group">
          <option value="">All deciding groups</option>
          {allDeciding.map((g) => <option key={g} value={g}>{`Decided by ${g}`}</option>)}
        </select>
        <select value={f.owner} onChange={(e) => setF('owner', e.target.value)} aria-label="Task's group">
          <option value="">All task groups</option>
          {allOwners.map((g) => <option key={g} value={g}>{`Tasks of ${g}`}</option>)}
        </select>
        <select value={f.priority} onChange={(e) => setF('priority', e.target.value)} aria-label="Priority">
          <option value="">All priorities</option>
          {PRIORITIES.map((p) => <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>)}
        </select>
        <select value={f.waiting} onChange={(e) => setF('waiting', e.target.value)} aria-label="Waiting">
          <option value="">On time and escalated</option>
          <option value="escalated">{`Escalated (over ${limit} days)`}</option>
          <option value="on_time">{`On time (${limit} days or less)`}</option>
        </select>
        <label className="date-f">Waited at least
          <input type="number" min={0} max={365} inputMode="numeric" placeholder="0" value={f.min_days} onChange={(e) => setF('min_days', e.target.value.replace(/\D/g, '').slice(0, 3))} aria-label="Waited at least (working days)" style={{ width: 70 }} />
          days
        </label>
        <ClearFilters active={filtering} onClear={clear} />
      </div>
      <p className="t2 small apv-fstate" aria-live="polite">
        {filtering ? `Showing ${items.length} of ${all.length} waiting decisions. The figures, charts, tables and Excel exports follow the filters.` : `${all.length} waiting decisions. The filters apply to the whole page and to the Excel exports.`}
      </p>

      <div className="kpis k5">
        <Kpi label="Waiting" value={items.length} sub="Leader decisions to come" tip="Every task and link waiting for a work group leader." />
        <Kpi label="Leader decisions" value={leaderN} sub="Tasks Ready to include" tip="Tasks submitted by their Focal Point, waiting for their own group's leader." />
        <Kpi label="Link reviews" value={linkN} sub="Links of submitted tasks" tip="What submitted tasks need from other groups (or deliver to them), waiting for those groups' leaders." />
        <Kpi label="Escalated" value={late.length} sub={`Over ${limit} working days`} tip="Decisions waiting longer than the TMO escalation days." />
        <Kpi label="Late in the plan" value={lateTasks.length} sub="Master Plan tasks behind plan" tip="Not started after the planned start, not finished after the planned finish, or with late activities." />
      </div>

      <Panel className={`apv-zone${lateTasks.length ? ' hot' : ''}`} title={`Late in the Master Plan${lateTasks.length ? ` · ${lateTasks.length}` : ''}`}
        tip="Master Plan tasks behind their plan, the most late first (working days). The group's Focal Point updates the progress of the activities; the leader follows up.">
        {lateTasks.length ? (
          <>
            <div className="tw"><table>
              <thead><tr><th>Task</th><th>Group</th><th>Late</th><th>Planned</th><th>Progress</th><th className="r">Action</th></tr></thead>
              <tbody>
                {latePage.rows.map((r) => (
                  <tr key={r.id}>
                    <td className="wide-cell"><Link to={`/tasks/${r.id}?tab=progress`}><span className="id">{r.code}</span> {r.title}</Link>{r.late_activities > 0 && <div className="t2 small">{`${r.late_activities} of ${r.activities} activities late`}</div>}</td>
                    <td className="person"><span className="tag wg">{r.work_group_code}</span> <span className="t2 small">{r.leader}</span></td>
                    <td className="nowrap"><b className="bad">{`${r.days_late} working day${r.days_late === 1 ? '' : 's'}`}</b><div className="t2 small">{r.late === 'start' ? 'Not started' : r.late === 'finish' ? 'Not finished' : 'Activities late'}</div></td>
                    <td className="mono small nowrap">{fmtDate(r.planned_start) || '—'} → {fmtDate(r.planned_finish) || '—'}</td>
                    <td><ProgressCell state={r.progress} percent={r.progress_percent} label={r.status_label} /></td>
                    <td className="r nowrap">{r.can_update
                      ? <Link className="btn sm pri" to={`/tasks/${r.id}?tab=progress`}>Update progress</Link>
                      : <Link className="btn sm ghost" to={`/tasks/${r.id}?tab=progress`}>Open</Link>}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
            {latePage.pager}
          </>
        ) : <p className="apv-clear">{filtering ? 'No late task matches the filters.' : 'No Master Plan task is late.'}</p>}
      </Panel>

      <Panel className={`apv-zone${late.length ? ' hot' : ''}`} title={`Escalation zone${late.length ? ` · ${late.length}` : ''}`}
        tip={`Decisions waiting longer than ${limit} working days, the longest first. Contact the leader named on each row.`}
        actions={late.length ? exportButton('escalated') : undefined}>
        {late.length ? (
          <>
          <ul className="apv-late">
            {zone.rows.map((i) => (
              <li key={i.key}>
                <Waiting days={i.days} since={i.kind === 'leader' ? i.row.waiting_since : i.row.waiting_since} limit={limit} escalated />
                <div className="apv-what">
                  <span className={`apv-kind ${i.kind}`}>{i.kind === 'leader' ? 'Leader decision' : 'Partner review'}</span>
                  {i.kind === 'leader' ? (
                    <Link to={`/tasks/${i.row.id}`}><span className="id">{i.row.code}</span> {i.row.title}</Link>
                  ) : (
                    <Link to={`/tasks/${i.row.task}`}><span className="id">{i.row.task_code}</span> {i.row.task_title}</Link>
                  )}
                  <span className="t2 small">{i.kind === 'leader' ? `${i.row.owner_role || 'Task'} · submitted ${fmtDate(i.row.waiting_since?.slice(0, 10) ?? null)}` : `${linkText(i.row)}: ${i.row.what || 'what is not filled in'}`}</span>
                </div>
                <div className="apv-who">
                  <span className="t2 small">Waiting for</span>
                  <b>{i.leader || 'No leader yet'}</b>
                  <span className="tag wg">{i.group}</span>
                </div>
                <PriorityPill priority={i.row.priority as Priority} compact />
              </li>
            ))}
          </ul>
          {zone.pager}
          </>
        ) : <p className="apv-clear">{filtering ? 'Nothing escalated matches the filters.' : `Nothing is late: every leader decision has waited ${limit} working day${limit === 1 ? '' : 's'} or less.`}</p>}
      </Panel>

      <Panel title="Waiting by deciding group" tip="Decisions waiting for each group's leader: within the escalation days, and escalated. Hover for the numbers.">
        <HBars rows={byGroup} empty="Nothing is waiting." />
        <Legend items={[{ name: `Within ${limit} working days`, color: ON_TIME }, { name: 'Escalated', color: LATE }]} />
      </Panel>

      <Panel title="Every waiting decision" tip="The longest waiting first. Use the filters at the top of the page to narrow it down."
        actions={exportButton(tab === 'leader' ? 'leader' : 'links', `Export ${tab === 'leader' ? 'leader decisions' : 'link reviews'} to Excel`)}>
        <div className="view-tabs" role="tablist" aria-label="Decisions">
          <button type="button" role="tab" aria-selected={tab === 'leader'} className={tab === 'leader' ? 'on' : ''} onClick={() => setTab('leader')}>
            Leader decisions <b className="count">{leaderN}</b>
          </button>
          <button type="button" role="tab" aria-selected={tab === 'links'} className={tab === 'links' ? 'on' : ''} onClick={() => setTab('links')}>
            Link reviews <b className="count">{linkN}</b>
          </button>
        </div>
        {shown.length ? (
          <>
            <div className="tw">
              {tab === 'leader' ? (
                <table>
                  <thead><tr><th>Task</th><th>Group</th><th>Waiting for</th><th>Type</th><th>Priority</th><th>Check</th><th>Submitted</th><th>Waiting</th></tr></thead>
                  <tbody>
                    {table.rows.map((i) => i.kind === 'leader' && (
                      <tr key={i.key} className={i.escalated ? 'apv-row-late' : undefined}>
                        <td className="wide-cell"><Link to={`/tasks/${i.row.id}`}><span className="id">{i.row.code}</span> {i.row.title}</Link></td>
                        <td><span className="tag wg">{i.row.work_group_code}</span></td>
                        <td>{i.row.leader || <span className="t2">No leader yet</span>}</td>
                        <td>{i.row.owner_role ? <span className={`tag own-${i.row.owner_role.toLowerCase()}`}>{i.row.owner_role}</span> : '—'}</td>
                        <td><PriorityPill priority={i.row.priority} compact /></td>
                        <td><CheckBadge summary={i.row.check_summary} /></td>
                        <td className="mono small nowrap">{fmtDate(i.row.waiting_since?.slice(0, 10) ?? null)}</td>
                        <td><Waiting days={i.days} since={i.row.waiting_since} limit={limit} escalated={i.escalated} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <table>
                  <thead><tr><th>Link</th><th>Task</th><th>What</th><th>Their task</th><th>Waiting for</th><th>Priority</th><th>Waiting</th></tr></thead>
                  <tbody>
                    {table.rows.map((i) => i.kind === 'link' && (
                      <tr key={i.key} className={i.escalated ? 'apv-row-late' : undefined}>
                        <td className="nowrap"><span className={`dir dir-${i.row.kind}`}>{i.row.kind === 'partner' ? 'Needs from' : 'Delivers to'}</span><div className="t2">{i.row.from_group} → {i.row.group}</div></td>
                        <td className="wide-cell"><Link to={`/tasks/${i.row.task}`}><span className="id">{i.row.task_code}</span> {i.row.task_title}</Link><div><StatusPill status={i.row.task_status} /></div></td>
                        <td className="wide-cell">{i.row.what || <span className="t2">Not filled in</span>}</td>
                        <td className="nowrap">{i.row.their_task ? <Link className="id" to={`/tasks/${i.row.their_task}`}>{i.row.their_task_ref}</Link> : <span className="id">{i.row.their_task_ref || '—'}</span>}{i.row.their_task_status && <div><StatusPill status={i.row.their_task_status as Status} /></div>}</td>
                        <td>{i.row.group_leader || <span className="t2">No leader yet</span>} <span className="tag wg">{i.row.group}</span></td>
                        <td><PriorityPill priority={i.row.priority} compact /></td>
                        <td><Waiting days={i.days} since={i.row.waiting_since} limit={limit} escalated={i.escalated} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            {table.pager}
          </>
        ) : <Empty>{filtering ? 'Nothing matches the filters.' : tab === 'leader' ? 'No task waits for its leader.' : 'No link waits for a review.'}</Empty>}
      </Panel>
    </div>
  );
}
