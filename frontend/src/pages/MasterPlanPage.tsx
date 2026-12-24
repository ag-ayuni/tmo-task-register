import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import { useAddressParams } from '../lib/addressParams';
import { useMasterPlan, useTransition } from '../api/queries';
import type { MasterPlanRow, Status } from '../api/types';
import { HBars, Legend } from '../components/charts';
import type { DrillTask } from '../components/Drill';
import PlanGantt from '../components/PlanGantt';
import { useScope } from '../components/WorkGroupScope';
import { useConfirm, useConfirmWithReason } from '../components/Confirm';
import PriorityPill from '../components/PriorityPill';
import ExtraTags, { ExtraSearch } from '../components/ExtraTags';
import { useAuth } from '../auth/AuthContext';
import { matchesExtra } from '../lib/extraSearch';
import { CheckBadge, ClearFilters, Empty, ErrorText, Kpi, Loading, Pager, Panel, StatusPill, usePaging } from '../components/ui';
import { PRIORITIES, STATUS_LABEL } from '../lib/fields';
import { addDays, fmtDate, parseDate, todayIso, workingDays } from '../lib/format';
import { useEntrance } from '../lib/motion';
import { useRefs } from '../lib/useRefs';

// The lifecycle stages offered by the filter, in their order.
const LIFECYCLE: Status[] = ['in_master_plan', 'leader_approved', 'ready', 'needs_completion', 'draft'];

export default function MasterPlanPage() {
  const { wg } = useScope();
  const { me } = useAuth();
  const canExtra = !!(me?.permissions.tmo || me?.permissions.admin); // 1.52: the TMO and administrators
  const refs = useRefs();
  // Every stage (?all=1): the lifecycle filter can show any of them; the figures use only their own stages.
  const plan = useMasterPlan(wg, true);
  const transition = useTransition();
  const confirm = useConfirm();
  const confirmWithReason = useConfirmWithReason();
  const paging = usePaging(50);
  // The TMO's two decisions on a Leader Approved task, and sending a planned task back: confirmed first.
  const include = async (r: MasterPlanRow) => {
    const ok = await confirm({
      title: 'Include this task in the Master Plan?',
      message: <><p className="confirm-subject">{r.code} – {r.title}</p><p>It joins the consolidated plan and is locked for its group.</p></>,
      confirmLabel: 'Include',
      tone: 'primary',
    });
    if (ok) transition.mutate({ id: r.id, status: 'in_master_plan' });
  };
  const sendBack = async (r: MasterPlanRow) => {
    const note = await confirmWithReason({
      title: r.status === 'in_master_plan' ? 'Unlock this task and send it back to its group?' : 'Send this task back to its group?',
      message: <><p className="confirm-subject">{r.code} – {r.title}</p><p>{r.status === 'in_master_plan' ? 'It leaves the Master Plan and is unlocked for its group. ' : ''}It goes back to its Focal Point as Needs completion; once completed, the leader decides again.</p></>,
      confirmLabel: 'Send back',
      reason: { label: 'What the group must complete', required: true, placeholder: 'For example: agree the dates with the partner group' },
    });
    if (note !== null) transition.mutate({ id: r.id, status: 'needs_completion', note });
  };
  const [mode, setMode] = useState<'table' | 'gantt'>('table');
  const [open, setOpen] = useState<Set<number>>(new Set());
  const [full, setFull] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const sched = useRef<HTMLDivElement>(null);
  useEntrance(root, wg, !!plan.data);
  useEntrance(sched, `${mode}-${full}`, !!plan.data);

  // Full screen = the schedule over the whole window; Esc goes back. The page behind does not scroll meanwhile.
  useEffect(() => {
    document.body.classList.toggle('mp-locked', full);
    if (!full) return () => document.body.classList.remove('mp-locked');
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setFull(false);
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.classList.remove('mp-locked');
    };
  }, [full]);

  const { included, waiting, wbs } = useMemo(() => {
    const rows = plan.data ?? [];
    const inc = rows.filter((r) => r.status === 'in_master_plan');
    const dirIndex = (r: MasterPlanRow) => {
      const own = refs.directions.filter((d) => d.work_group === r.work_group);
      const i = own.findIndex((d) => d.id === r.direction);
      return i < 0 ? 99 : i + 1;
    };
    inc.sort((a, b) => a.work_group_code.localeCompare(b.work_group_code) || dirIndex(a) - dirIndex(b) || (a.planned_start ?? '').localeCompare(b.planned_start ?? ''));
    const counter = new Map<string, number>();
    const codes = new Map<number, string>();
    for (const r of inc) {
      const key = `${r.work_group_code}.${dirIndex(r)}`;
      counter.set(key, (counter.get(key) ?? 0) + 1);
      codes.set(r.id, `${wg ? '' : `${r.work_group_code} `}${dirIndex(r)}.${counter.get(key)}`);
    }
    return { included: inc, waiting: rows.filter((r) => r.status === 'leader_approved'), wbs: codes };
  }, [plan.data, refs.directions, wg]);

  // The schedule and the Gantt timeline share one set of filters, kept in the address (?direction=…),
  // so a filtered plan can be shared. Lifecycle is "In Master Plan" unless chosen otherwise.
  const [params, setParams] = useAddressParams();
  const f = {
    direction: params.get('direction') ?? '',
    workstream: params.get('workstream') ?? '',
    group: wg ? '' : params.get('group') ?? '',
    lifecycle: params.get('lifecycle') ?? 'in_master_plan',
    priority: params.get('priority') ?? '',
    // 1.50.2: the TMO's additional fields (the TMO and administrators only).
    extra: params.get('extra') ?? '',
  };
  const setFilter = (key: keyof typeof f, value: string) => {
    const next = new URLSearchParams(params);
    if (value && !(key === 'lifecycle' && value === 'in_master_plan')) next.set(key, value);
    else next.delete(key);
    // A direction belongs to one work group: choosing another group clears it.
    if (key === 'group') next.delete('direction');
    setParams(next);
    paging.reset();
  };
  const filtered = !!(f.direction || f.workstream || f.group || f.priority || f.extra || f.lifecycle !== 'in_master_plan');
  const clearFilters = () => {
    const next = new URLSearchParams(params);
    for (const k of ['direction', 'workstream', 'group', 'lifecycle', 'priority', 'extra']) next.delete(k);
    setParams(next);
    paging.reset();
  };
  const matches = (r: MasterPlanRow) =>
    (!f.direction || String(r.direction) === f.direction)
    && (!f.workstream || String(r.workstream) === f.workstream)
    && (!f.group || String(r.work_group) === f.group)
    && (f.lifecycle === 'all' || r.status === f.lifecycle)
    && (!f.priority || r.priority === f.priority)
    && (!canExtra || matchesExtra(r.extra_fields, f.extra));
  // Tasks of other stages follow the included ones, in the same order (group, direction, start).
  const address = params.toString();
  const schedule = useMemo(() => {
    const order = new Map(included.map((r, i) => [r.id, i]));
    return (plan.data ?? []).filter(matches).sort((a, b) =>
      (order.get(a.id) ?? 1e6) - (order.get(b.id) ?? 1e6)
      || a.work_group_code.localeCompare(b.work_group_code) || (a.planned_start ?? '9').localeCompare(b.planned_start ?? '9'));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `matches` is derived from `f` (the address)
  }, [plan.data, included, address, wg]);
  const filterDirections = refs.directions.filter((d) => (!wg || d.work_group === wg) && (!f.group || String(d.work_group) === f.group));

  if (plan.error) return <ErrorText error={plan.error} />;
  if (!plan.data) return <Loading />;
  const groups = new Set(included.map((r) => r.work_group_code)).size;
  const page = schedule.slice((paging.page - 1) * paging.size, paging.page * paging.size);
  const asDrill = (r: MasterPlanRow, why?: string): DrillTask => ({ ...r, why });
  const tasks = (title: string, rows: MasterPlanRow[], why?: (r: MasterPlanRow) => string) => ({ title, rows: rows.map((r) => asDrill(r, why?.(r))) });

  // Planned progress: how much of the included work the plan expects done by today, weighted by working days.
  const today = todayIso();
  const dated = included.filter((r) => r.planned_start && r.planned_finish);
  const weight = (r: MasterPlanRow) => r.duration_days || 1;
  const totalW = dated.reduce((n, r) => n + weight(r), 0) || 1;
  const share = (r: MasterPlanRow, at: string) => {
    if (!r.planned_start || !r.planned_finish) return 0;
    const done = workingDays(r.planned_start, at < r.planned_finish ? at : r.planned_finish) ?? 0;
    return at < r.planned_start ? 0 : Math.min(1, done / weight(r));
  };
  const plannedNow = Math.round((dated.reduce((n, r) => n + weight(r) * share(r, today), 0) / totalW) * 100);
  const running = included.filter((r) => r.planned_start && r.planned_finish && r.planned_start <= today && today <= r.planned_finish);


  // Plan by work group, and what finishes next
  const byGroup = [...new Set([...included, ...waiting].map((r) => r.work_group_code))].sort().map((code) => ({
    code, inc: included.filter((r) => r.work_group_code === code), wait: waiting.filter((r) => r.work_group_code === code),
  }));
  const horizon = addDays(today, 45);
  const allActs = included.flatMap((r) => r.activities.map((a) => ({ ...a, task: r })));
  const next = [
    ...included.filter((r) => r.planned_finish && r.planned_finish >= today && r.planned_finish <= horizon).map((r) => ({ date: r.planned_finish as string, id: r.id, what: 'Task finishes', name: r.title, code: r.code, tone: 'var(--s-in_master_plan)', tab: '' })),
    ...allActs.filter((a) => a.finish_date >= today && a.finish_date <= horizon).map((a) => ({ date: a.finish_date, id: a.task.id, what: a.code, name: a.name, code: a.task.code, tone: 'var(--amber)', tab: '?tab=activities' })),
  ].sort((a, b) => a.date.localeCompare(b.date)).slice(0, 6);
  const inDays = (d: string) => {
    const n = Math.round((parseDate(d).getTime() - parseDate(today).getTime()) / 864e5);
    return n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : `In ${n} days`;
  };
  const toggle = (id: number) => {
    const next = new Set(open);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setOpen(next);
  };

  return (
    <div className="stack" ref={root}>
      <div className="kpis">
        <Kpi label="In the Master Plan" value={included.length} sub={`from ${groups} work group${groups === 1 ? '' : 's'}`} tip="Tasks the TMO has included." drill={tasks('In the Master Plan', included)} />
        <Kpi label="Planned progress" value={`${plannedNow}%`} sub="Due by today, by working days" tip="The share of the included work the plan expects to be done by today, weighted by working days. The register plans work; it does not record actual progress." />
        <Kpi label="Running now" value={running.length} sub="Planned dates include today" tip="Included tasks whose planned start and finish include today." drill={tasks('Running now', running, (r) => `${fmtDate(r.planned_start)} → ${fmtDate(r.planned_finish)}`)} />
        <Kpi label="Waiting for the TMO" value={waiting.length} sub="Ready to include" tip="Tasks marked Ready by their group, not yet included. See the TMO inbox below." drill={tasks('Waiting for the TMO', waiting)} />
        <Kpi label="Not OK" value={included.filter((r) => !r.check_summary.ok).length} sub="Included tasks to fix" tip="Included tasks whose automatic check is no longer OK, for example after a partner changed its task." drill={tasks('Not OK', included.filter((r) => !r.check_summary.ok))} />
      </div>

      <div ref={sched} className={`mp-sched ${full ? 'maxi' : ''}`}>
        <div className="filters mp-filters" role="group" aria-label="Filter the schedule and the timeline">
          <select value={f.direction} onChange={(e) => setFilter('direction', e.target.value)} aria-label="Direction">
            <option value="">All directions</option>
            {filterDirections.map((d) => <option key={d.id} value={d.id}>{`${d.code} – ${d.title}`}</option>)}
          </select>
          <select value={f.workstream} onChange={(e) => setFilter('workstream', e.target.value)} aria-label="Workstream">
            <option value="">All workstreams</option>
            {refs.list('workstream').map((w) => <option key={w.id} value={w.id}>{w.value}</option>)}
          </select>
          {!wg && (
            <select value={f.group} onChange={(e) => setFilter('group', e.target.value)} aria-label="Work group">
              <option value="">All work groups</option>
              {refs.groups.map((g) => <option key={g.id} value={g.id}>{`${g.code} – ${g.name}`}</option>)}
            </select>
          )}
          <select value={f.lifecycle} onChange={(e) => setFilter('lifecycle', e.target.value)} aria-label="Lifecycle">
            {LIFECYCLE.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
            <option value="all">All stages</option>
          </select>
          <select value={f.priority} onChange={(e) => setFilter('priority', e.target.value)} aria-label="Priority">
            <option value="">All priorities</option>
            {PRIORITIES.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
          {canExtra && <ExtraSearch value={f.extra} onChange={(v) => setFilter('extra', v)} />}
          <ClearFilters active={filtered} onClear={clearFilters} />
          <span className="t2 small">{`${schedule.length} ${schedule.length === 1 ? 'task' : 'tasks'} · the filters apply to both views`}</span>
        </div>
        <div className="filters mp-bar">
          <div className="seg" role="group" aria-label="Plan view">
            <button type="button" className={mode === 'table' ? 'on' : ''} onClick={() => setMode('table')}>Schedule</button>
            <button type="button" className={mode === 'gantt' ? 'on' : ''} onClick={() => setMode('gantt')}>Gantt timeline</button>
          </div>
          <span className="dim small">{mode === 'table' ? 'Expand a task to see its activities.' : 'Bars are planned dates; the red line is today.'}</span>
          <button type="button" className="btn sm mp-full" aria-pressed={full} data-tip={full ? 'Back to the normal page (Esc)' : 'Show the schedule over the whole window'} onClick={() => setFull(!full)}>
            {full ? '✕ Exit full screen' : '⤢ Full screen'}
          </button>
        </div>
        {mode === 'gantt' ? (
          <PlanGantt wg={wg} match={matches} filterKey={params.toString()} />
        ) : (
          <Panel title="Master Plan schedule" tip="WBS = direction number . task number within each work group.">
            {schedule.length ? (
              <>
                <div className="tw"><table>
                  <thead><tr><th>WBS</th><th>ID</th><th>Task / activity</th><th>Start</th><th>Finish</th><th className="r">Days</th><th>Waits for</th><th>Status</th></tr></thead>
                  <tbody>
                    {page.map((r) => (
                      <Fragment key={r.id}>
                        <tr>
                          <td className="mono nowrap">
                            <button type="button" className="mx" onClick={() => toggle(r.id)} aria-label={`${open.has(r.id) ? 'Collapse' : 'Expand'} ${r.code}`}>{open.has(r.id) ? '▾' : '▸'}</button> {wbs.get(r.id) ?? '—'}
                          </td>
                          <td className="id"><Link to={`/tasks/${r.id}`}>{r.code}</Link></td>
                          <td className="wide-cell"><div className="t1">{r.title} <PriorityPill priority={r.priority} compact /></div><div className="t2">{r.owner_role} · {r.activities.length} activities{r.partner_codes.length ? ` · partners ${r.partner_codes.join(', ')}` : ''}</div>
                            {canExtra && f.extra && <ExtraTags fields={r.extra_fields} query={f.extra} />}</td>
                          <td className="mono small nowrap">{fmtDate(r.planned_start)}</td>
                          <td className="mono small nowrap">{fmtDate(r.planned_finish)}</td>
                          <td className="num r">{r.duration_days ?? ''}</td>
                          <td className="mono small">{r.waits_for.join(', ') || '—'}</td>
                          <td className="nowrap"><StatusPill status={r.status} />{r.can_release && (
                            <button type="button" className="btn ghost sm" onClick={() => void sendBack(r)} data-tip="Only the TMO can unlock a task in the Master Plan; a task whose work has started stays locked.">Unlock and send back</button>)}</td>
                        </tr>
                        {open.has(r.id) && (
                          <>
                            {r.activities.map((a, i) => (
                              <tr key={`a${a.id}`} className="sub-row">
                                <td className="mono">{wbs.get(r.id)}.{i + 1}</td><td className="mono">{a.code.slice(-3)}</td>
                                <td>{a.name}<div className="t2">{a.owner_name}</div></td>
                                <td className="mono small">{fmtDate(a.start_date)}</td><td className="mono small">{fmtDate(a.finish_date)}</td>
                                <td className="num r">{a.duration_days ?? ''}</td>
                                <td className="mono small">{a.predecessors.map((p) => p.slice(-3)).join(', ') || '—'}</td><td />
                              </tr>
                            ))}
                            {!r.activities.length && <tr className="sub-row"><td colSpan={8}>No activities recorded. A big task lists its activities on its task page once they are known.</td></tr>}
                          </>
                        )}
                      </Fragment>
                    ))}
                  </tbody>
                </table></div>
                <Pager count={schedule.length} page={paging.page} size={paging.size} onPage={paging.setPage} onSize={paging.setSize} />
              </>
            ) : <Empty>{filtered ? 'No task matches these filters.' : 'No task is in the Master Plan yet.'}</Empty>}
          </Panel>
        )}
      </div>

      <div className="grid g2">
        <Panel title="Plan by work group" tip="Each work group's tasks in the Master Plan and those waiting for the TMO. Click a number to see the tasks.">
          <HBars
            empty="No task in the Master Plan yet."
            rows={byGroup.map((g) => ({
              key: g.code,
              label: <><b className="mono">{g.code}</b> {refs.groups.find((x) => x.code === g.code)?.name}</>,
              count: g.inc.length + g.wait.length,
              drill: tasks(`${g.code} – ${refs.groups.find((x) => x.code === g.code)?.name ?? ''}`, [...g.inc, ...g.wait]),
              parts: [
                { value: g.inc.length, color: 'var(--s-in_master_plan)', tip: `${g.code} · In Master Plan: ${g.inc.length}` },
                { value: g.wait.length, color: 'var(--s-leader_approved)', tip: `${g.code} · Leader Approved: ${g.wait.length}` },
              ],
            }))}
          />
          <Legend items={[{ name: 'In Master Plan', color: 'var(--s-in_master_plan)' }, { name: 'Leader Approved', color: 'var(--s-leader_approved)' }]} />
        </Panel>
        <Panel title="Next finishes" tip="Included tasks and their activities due to finish in the next 45 days.">
          {next.length ? (
            <div className="nx">
              {next.map((x, i) => (
                <Link key={i} to={`/tasks/${x.id}${x.tab}`} className="it" data-tip={`${x.code} · ${x.name}`}>
                  <span className="dot" style={{ ['--c' as string]: x.tone }} />
                  <span className="nx-t"><span className="mono dim small">{x.what} · {fmtDate(x.date)}</span><span className="nx-n">{x.name}</span></span>
                  <span className="in">{inDays(x.date)}</span>
                </Link>
              ))}
            </div>
          ) : <Empty>Nothing is due to finish in the next 45 days.</Empty>}
        </Panel>
      </div>


      <Panel title={`TMO decisions${waiting.length ? ` · ${waiting.length}` : ''}`} tip="Tasks their work group leader approved (Leader Approved). The TMO checks their links with other groups and their dates, then includes them in the Master Plan, or sends them back to the group with a reason. A task whose check is not OK cannot be included.">
        <ErrorText error={transition.error} />
        {waiting.length ? (
          <div className="list">
            {waiting.map((r) => (
              <div key={r.id} className="li li4">
                <Link to={`/tasks/${r.id}`} className="mono acc">{r.code}</Link>
                <span>{r.title}<span className="sub mono">{fmtDate(r.planned_start)} → {fmtDate(r.planned_finish)} · {r.partner_codes.length} partner(s){r.owner_role ? ` · ${r.owner_role}` : ''}{r.approval_by_name ? ` · approved by ${r.approval_by_name}` : ''}</span></span>
                <CheckBadge summary={r.check_summary} />
                {r.can_include || r.can_return ? (
                  <span className="nowrap tmo-act">
                    {r.can_include && <button type="button" className="btn sm pri" disabled={transition.isPending} onClick={() => void include(r)}>Include</button>}
                    {r.can_return && <button type="button" className="btn sm" disabled={transition.isPending} onClick={() => void sendBack(r)}>Send back</button>}
                  </span>
                ) : <span className="dim small">TMO decides</span>}
              </div>
            ))}
          </div>
        ) : <Empty>No task is waiting for the TMO. Tasks come here once their work group leader approves them.</Empty>}
      </Panel>
    </div>
  );
}
