import { Fragment, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import { useAddressParams } from '../lib/addressParams';
import { useAllActivities, useMembers } from '../api/queries';
import type { Activity, GroupMember, OwnerMode, Priority, Status } from '../api/types';
import { HBars, Legend } from '../components/charts';
import type { DrillSpec } from '../components/Drill';
import { Num } from '../components/Drill';
import PriorityPill from '../components/PriorityPill';
import { useScope } from '../components/WorkGroupScope';
import { ClearFilters, Empty, ErrorText, Kpi, Loading, Pager, Panel, StatusPill, usePaging } from '../components/ui';
import { ACTIVITY_STATES, activityState, toDrillActivity } from '../lib/activities';
import { PRIORITIES, STATUS_LABEL } from '../lib/fields';
import { addDays, fmtDate, monthEnd, monthFull, monthLabel, monthsBetween, parseDate, todayIso } from '../lib/format';
import { useEntrance } from '../lib/motion';
import { useRefs } from '../lib/useRefs';
import { toast } from '../components/Toasts';

/**
 * Workload by owner (1.39): how the activities of the detailed plans are spread over the people who own them.
 * Owners are group members (an activity's owners are members of the task's work group). Since 1.40 an
 * activity has no owner, one person, several people (it counts for each of them, marked shared) or the whole
 * work group (one row per group, or counted for every member with "Count whole-group activities for each
 * member"). Filters live in the page address, so a filtered view can be bookmarked or shared.
 */

const OWNERSHIP: { id: OwnerMode; label: string }[] = [
  { id: 'person', label: 'One person' },
  { id: 'people', label: 'Several people' },
  { id: 'group', label: 'Whole group' },
  { id: 'none', label: 'No owner yet' },
];
const modeOf = (a: Activity): OwnerMode => a.owner_mode ?? (a.owner ? 'person' : 'none');
const ownersOf = (a: Activity): number[] => a.owner_ids ?? (a.owner ? [a.owner] : []);
const ownershipText = (a: Activity) =>
  modeOf(a) === 'group' ? `Whole group (${a.work_group_code})` : modeOf(a) === 'people' ? `Shared: ${(a.owner_names ?? []).join(', ')}` : modeOf(a) === 'person' ? (a.owner_names?.[0] ?? a.owner_name) : 'No owner yet';

const TYPE_LABEL: Record<string, string> = { leader: 'Leader', coordinator: 'Focal Point', member: 'Member' };
const STATUS_ORDER: Status[] = ['draft', 'needs_completion', 'ready', 'leader_approved', 'in_master_plan'];
const NO_OWNER = 0;
/** More activities under way at once than this, in any month, marks a person as heavily loaded. */
const HEAVY = 4;

type Sort = 'activities' | 'running' | 'due' | 'past' | 'days' | 'peak' | 'name';
const SORTS: { id: Sort; label: string }[] = [
  { id: 'activities', label: 'Most activities' },
  { id: 'running', label: 'Most under way' },
  { id: 'due', label: 'Most due in 30 days' },
  { id: 'past', label: 'Most past finish date' },
  { id: 'days', label: 'Most working days' },
  { id: 'peak', label: 'Highest monthly peak' },
  { id: 'name', label: 'Name' },
];

interface OwnerRow {
  /** A member's id; minus the work group's id for a whole-group row; 0 for activities without an owner. */
  key: number;
  kind: 'person' | 'group' | 'none';
  name: string;
  /** Activities owned together with others (several people, or a whole group counted per member). */
  shared: number;
  member: GroupMember | null;
  group: string;
  acts: Activity[];
  tasks: number;
  running: number;
  upcoming: number;
  past: number;
  due: number;
  urgent: number;
  days: number;
  peak: number;
  next: string | null;
}

const acts = (title: string, rows: Activity[], sub?: string): DrillSpec => ({ kind: 'activities', title, sub, rows: rows.map(toDrillActivity) });
const overlaps = (a: Activity, from: Date, to: Date) => parseDate(a.start_date) <= to && parseDate(a.finish_date) >= from;

export default function WorkloadPage() {
  const { wg } = useScope();
  const refs = useRefs();
  const all = useAllActivities(wg);
  const members = useMembers();
  const [params, setParams] = useAddressParams();
  const root = useRef<HTMLDivElement>(null);
  const tablePaging = usePaging(50);
  const barPaging = usePaging(50);
  const heatPaging = usePaging(50);
  const [open, setOpen] = useState<Set<number>>(new Set());
  useEntrance(root, wg, !!all.data && !!members.data);

  const f = {
    q: params.get('q') ?? '',
    group: params.get('group') ?? '',
    type: params.get('type') ?? '',
    priority: params.get('priority') ?? '',
    state: params.get('state') ?? '',
    status: params.get('status') ?? '',
    from: params.get('from') ?? '',
    to: params.get('to') ?? '',
    idle: params.get('idle') === '1',
    own: params.get('own') ?? '',
    spread: params.get('spread') === '1',
    sort: (params.get('sort') as Sort) || 'activities',
  };
  const setF = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next);
    tablePaging.setPage(1);
    barPaging.setPage(1);
    heatPaging.setPage(1);
  };
  const filtered = ['q', 'group', 'type', 'priority', 'state', 'status', 'from', 'to', 'idle', 'own', 'spread'].some((k) => params.get(k));
  const clear = () => {
    const next = new URLSearchParams();
    if (params.get('sort')) next.set('sort', params.get('sort') as string);
    setParams(next);
  };

  const today = todayIso();
  const address = params.toString();
  const data = useMemo(() => {
    const list = all.data ?? [];
    const people = (members.data ?? []).filter((m) => m.is_active && (!wg || m.work_group === wg));
    const winFrom = f.from ? parseDate(f.from) : null;
    const winTo = f.to ? parseDate(f.to) : null;
    const state = new Map(list.map((a) => [a.id, activityState(a, today)]));
    const groupId = f.group ? Number(f.group) : null;
    const memberById = new Map((members.data ?? []).map((m) => [m.id, m]));
    const ofType = (a: Activity) => modeOf(a) === 'group' || ownersOf(a).some((id) => memberById.get(id)?.member_type === f.type);
    const shown = list.filter((a) =>
      (!groupId || a.work_group === groupId) &&
      (!f.priority || (a.task_priority ?? 'medium') === f.priority) &&
      (!f.state || state.get(a.id) === f.state) &&
      (!f.status || a.task_status === f.status) &&
      (!f.own || modeOf(a) === f.own) &&
      (!f.type || ofType(a)) &&
      (!winFrom || parseDate(a.finish_date) >= winFrom) &&
      (!winTo || parseDate(a.start_date) <= winTo));
    const soon = addDays(today, 30);
    const months = monthsBetween(
      f.from || ([...shown.map((a) => a.start_date)].sort()[0] ?? today),
      f.to || ([...shown.map((a) => a.finish_date)].sort().pop() ?? today),
    ).slice(0, 18);

    // Who each activity counts for: each named owner; the whole group (one row, or every member with
    // "spread"); nobody (the "No owner yet" row).
    const byOwner = new Map<number, Activity[]>();
    const add = (k: number, a: Activity) => byOwner.set(k, [...(byOwner.get(k) ?? []), a]);
    const membersOf = (g: number) => people.filter((m) => m.work_group === g);
    for (const a of shown) {
      const mode = modeOf(a);
      if (mode === 'group') {
        if (f.spread) membersOf(a.work_group).forEach((m) => add(m.id, a));
        else add(-a.work_group, a);
      } else if (mode === 'none' || !ownersOf(a).length) add(NO_OWNER, a);
      else ownersOf(a).forEach((id) => add(id, a));
    }
    const peopleIn = people.filter((m) => (!groupId || m.work_group === groupId) && (!f.type || m.member_type === f.type));
    const keys = new Set<number>([...byOwner.keys(), ...(f.idle ? peopleIn.map((m) => m.id) : [])]);
    const make = (key: number): OwnerRow => {
      const mine = byOwner.get(key) ?? [];
      const kind: OwnerRow['kind'] = key === NO_OWNER ? 'none' : key < 0 ? 'group' : 'person';
      const member = kind === 'person' ? memberById.get(key) ?? null : null;
      const perMonth = months.map((m) => mine.filter((a) => overlaps(a, m, monthEnd(m))).length);
      const groupCode = kind === 'group' ? refs.group(-key)?.code ?? mine[0]?.work_group_code ?? '' : '';
      const nameIn = (a: Activity) => a.owner_names?.[ownersOf(a).indexOf(key)] ?? '';
      return {
        key,
        kind,
        name: kind === 'none' ? 'No owner yet' : kind === 'group' ? `Whole group · ${groupCode}` : member?.name ?? (mine.map(nameIn).find(Boolean) || '—'),
        shared: kind === 'person' ? mine.filter((a) => modeOf(a) !== 'person').length : 0,
        member,
        group: kind === 'group' ? groupCode : member?.work_group_code ?? mine[0]?.work_group_code ?? '',
        acts: mine,
        tasks: new Set(mine.map((a) => a.task)).size,
        running: mine.filter((a) => state.get(a.id) === 'running').length,
        upcoming: mine.filter((a) => state.get(a.id) === 'upcoming').length,
        past: mine.filter((a) => state.get(a.id) === 'past').length,
        due: mine.filter((a) => a.finish_date >= today && a.finish_date <= soon).length,
        urgent: mine.filter((a) => a.task_priority === 'critical' || a.task_priority === 'high').length,
        days: mine.reduce((n, a) => n + (a.duration_days ?? 0), 0),
        peak: Math.max(0, ...perMonth),
        next: mine.map((a) => a.finish_date).filter((d) => d >= today).sort()[0] ?? null,
      };
    };
    const needle = f.q.trim().toLowerCase();
    const rows = [...keys].map(make).filter((r) =>
      !needle || `${r.name} ${r.group} ${r.member?.job_title ?? ''}`.toLowerCase().includes(needle));
    const cmp: Record<Sort, (a: OwnerRow, b: OwnerRow) => number> = {
      activities: (a, b) => b.acts.length - a.acts.length,
      running: (a, b) => b.running - a.running,
      due: (a, b) => b.due - a.due,
      past: (a, b) => b.past - a.past,
      days: (a, b) => b.days - a.days,
      peak: (a, b) => b.peak - a.peak,
      name: (a, b) => a.name.localeCompare(b.name),
    };
    // People first, then whole-group rows, then the activities without an owner.
    const rank = { person: 0, group: 1, none: 2 } as const;
    rows.sort((a, b) => rank[a.kind] - rank[b.kind] || cmp[f.sort](a, b) || a.name.localeCompare(b.name));
    const owned = rows.filter((r) => r.kind === 'person');
    const idle = peopleIn.filter((m) => !byOwner.has(m.id) && !(f.spread === false && shown.some((a) => modeOf(a) === 'group' && a.work_group === m.work_group)));
    return { list, shown, state, months, rows, owned, idle, peopleIn, soon };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- f is derived from the address
  }, [all.data, members.data, wg, today, address]);

  if (all.error || members.error) return <ErrorText error={all.error || members.error} />;
  if (!all.data || !members.data || !refs.ready) return <Loading />;

  const { shown, state, months, rows, owned, idle, peopleIn, soon } = data;
  const withActs = owned.filter((r) => r.acts.length);
  const noOwner = shown.filter((a) => modeOf(a) === 'none' || (modeOf(a) !== 'group' && !ownersOf(a).length));
  const heavy = withActs.filter((r) => r.peak > HEAVY);
  const due = shown.filter((a) => a.finish_date >= today && a.finish_date <= soon);
  const todayIdx = months.findIndex((m) => parseDate(today) >= m && parseDate(today) <= monthEnd(m));
  const pageOf = <T,>(items: T[], p: { page: number; size: number }) => items.slice((p.page - 1) * p.size, p.page * p.size);
  const stateParts = (r: OwnerRow) => ACTIVITY_STATES.map((st) => {
    const n = r.acts.filter((a) => state.get(a.id) === st.key).length;
    return { value: n, color: st.tone, tip: `${r.name} · ${st.label}: ${n}` };
  });

  // Charts
  const barRows = rows.filter((r) => r.acts.length).map((r) => ({
    key: String(r.key),
    label: <>{r.kind !== 'person' ? <span className="t2">{r.name}</span> : r.name} {r.kind === 'person' && r.group && <span className="tag wg">{r.group}</span>}{r.shared > 0 && <span className="t2 small">{` · ${r.shared} shared`}</span>}</>,
    tip: r.member?.job_title || undefined,
    count: r.acts.length,
    drill: acts(r.name, r.acts),
    parts: stateParts(r),
  }));

  // Monthly load: activities under way per owner and month.
  const heatRows = rows.filter((r) => r.acts.length);
  const heatMax = Math.max(1, ...heatRows.flatMap((r) => months.map((m) => r.acts.filter((a) => overlaps(a, m, monthEnd(m))).length)));

  const download = () => {
    const head = ['Owner', 'Work group', 'Role in group', 'Job title', 'Activities', 'Shared', 'Tasks', 'Under way', 'Upcoming', 'Past finish date', 'Due in 30 days', 'Critical or high', 'Working days', 'Monthly peak', 'Next finish'];
    const cell = (v: string | number | null) => {
      const t = v === null ? '' : String(v);
      const safe = /^[=+\-@]/.test(t) ? `'${t}` : t; // no spreadsheet formulas (CSV injection)
      return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
    };
    const lines = rows.map((r) => [r.name, r.group, r.member?.member_type ? TYPE_LABEL[r.member.member_type] : '', r.member?.job_title ?? '', r.acts.length, r.shared, r.tasks, r.running, r.upcoming, r.past, r.due, r.urgent, r.days, r.peak, r.next].map(cell).join(','));
    const blob = new Blob([`${String.fromCharCode(0xfeff)}${[head.join(','), ...lines].join('\n')}`], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `task-register-workload-${today}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    toast(`${a.download} is in your downloads folder.`, 'Workload downloaded');
  };
  const toggle = (k: number) => setOpen((s) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n; });

  return (
    <div className="stack" ref={root}>
      <div className="filters wl-filters" role="group" aria-label="Filter the workload">
        <input type="search" placeholder="Search a person" value={f.q} onChange={(e) => setF('q', e.target.value)} aria-label="Search a person" />
        {!wg && (
          <select value={f.group} onChange={(e) => setF('group', e.target.value)} aria-label="Work group">
            <option value="">All work groups</option>
            {refs.groups.map((g) => <option key={g.id} value={g.id}>{g.code} – {g.name}</option>)}
          </select>
        )}
        <select value={f.type} onChange={(e) => setF('type', e.target.value)} aria-label="Role in the group">
          <option value="">Every role</option>
          <option value="leader">Leaders</option>
          <option value="coordinator">Focal Points</option>
          <option value="member">Members</option>
        </select>
        <select value={f.own} onChange={(e) => setF('own', e.target.value)} aria-label="Ownership">
          <option value="">Every ownership</option>
          {OWNERSHIP.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
        <select value={f.state} onChange={(e) => setF('state', e.target.value)} aria-label="Activity state">
          <option value="">Every activity state</option>
          {ACTIVITY_STATES.map((st) => <option key={st.key} value={st.key}>{st.label}</option>)}
        </select>
        <select value={f.priority} onChange={(e) => setF('priority', e.target.value)} aria-label="Task priority">
          <option value="">Every priority</option>
          {PRIORITIES.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
        <select value={f.status} onChange={(e) => setF('status', e.target.value)} aria-label="Task lifecycle">
          <option value="">Every lifecycle stage</option>
          {STATUS_ORDER.map((st) => <option key={st} value={st}>{STATUS_LABEL[st]}</option>)}
        </select>
        <label className="wl-date"><span>From</span><input type="date" value={f.from} onChange={(e) => setF('from', e.target.value)} aria-label="Activities running from" /></label>
        <label className="wl-date"><span>To</span><input type="date" value={f.to} onChange={(e) => setF('to', e.target.value)} aria-label="Activities running until" /></label>
        <label className="wl-chk"><input type="checkbox" checked={f.idle} onChange={(e) => setF('idle', e.target.checked ? '1' : '')} /> People without activities</label>
        <label className="wl-chk" data-tip="Off: whole-group activities have a row of their own per group. On: they count for every member of the group."><input type="checkbox" checked={f.spread} onChange={(e) => setF('spread', e.target.checked ? '1' : '')} /> Count whole-group activities for each member</label>
        <ClearFilters active={filtered} onClear={clear} />
      </div>

      <div className="kpis">
        <Kpi label="Owners" value={withActs.length} small={` / ${peopleIn.length}`} sub="Members who own activities" tip="Group members who own at least one of the activities shown, of the active members in scope." />
        <Kpi label="Activities" value={shown.length} sub={`${shown.length - noOwner.length} with an owner`} tip="Activities matching the filters." drill={acts('Activities', shown)} />
        <Kpi label="Due in 30 days" value={due.length} sub="Planned finish soon" tip="Activities whose planned finish is in the next 30 days." drill={acts('Due in the next 30 days', due)} />
        <Kpi label="Heavily loaded" value={heavy.length} sub={`More than ${HEAVY} at once in a month`} tip={`People with more than ${HEAVY} activities under way in the same month: check that the plan is realistic.`}
          drill={acts('Heavily loaded people', heavy.flatMap((r) => r.acts))} />
        <Kpi label="Without owner" value={noOwner.length} sub={`${idle.length} members without activities`} tip="Activities with no owner yet, and active members in scope who own none." drill={acts('Without owner', noOwner)} />
      </div>

      <Panel title="Activities per owner" tip="Activities each person owns, by where they stand. Click a number to see them." actions={<span className="dim small">{`${barRows.length} people`}</span>}>
        <HBars rows={pageOf(barRows, barPaging)} empty="No activities match the filters." />
        <Legend items={ACTIVITY_STATES.map((st) => ({ name: st.label, color: st.tone }))} />
        {barRows.length > 10 && <Pager count={barRows.length} page={barPaging.page} size={barPaging.size} onPage={barPaging.setPage} onSize={barPaging.setSize} />}
      </Panel>

      <Panel title="Monthly load" tip="Activities under way for each person in each month (an activity counts in every month it runs). Darker is busier; the current month is outlined. Click a cell to see the activities."
        actions={<span className="dim small">{months.length ? `${monthFull(months[0])} – ${monthFull(months[months.length - 1])}` : ''}</span>}>
        {heatRows.length && months.length ? (
          <>
            <div className="tw">
              <table className="heat">
                <thead>
                  <tr><th>Owner</th>{months.map((m, i) => <th key={m.toISOString()} className={i === todayIdx ? 'now' : ''}>{monthLabel(m)}</th>)}<th className="num">Peak</th></tr>
                </thead>
                <tbody>
                  {pageOf(heatRows, heatPaging).map((r) => (
                    <tr key={r.key}>
                      <th scope="row">{r.name} {r.group && <span className="tag wg">{r.group}</span>}</th>
                      {months.map((m, i) => {
                        const mine = r.acts.filter((a) => overlaps(a, m, monthEnd(m)));
                        const n = mine.length;
                        return (
                          <td key={m.toISOString()} className={`${i === todayIdx ? 'now' : ''}${n > HEAVY ? ' heavy' : ''}`} style={{ ['--h' as string]: n ? 0.12 + 0.88 * (n / heatMax) : 0 }}
                            data-tip={`${r.name} · ${monthFull(m)}: ${n} ${n === 1 ? 'activity' : 'activities'}`}>
                            {n ? <Num value={n} drill={acts(`${r.name} · ${monthFull(m)}`, mine)} /> : ''}
                          </td>
                        );
                      })}
                      <td className={`num${r.peak > HEAVY ? ' bad' : ''}`}>{r.peak}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {heatRows.length > 10 && <Pager count={heatRows.length} page={heatPaging.page} size={heatPaging.size} onPage={heatPaging.setPage} onSize={heatPaging.setSize} />}
          </>
        ) : <Empty>No activities match the filters.</Empty>}
      </Panel>

      <Panel title="Workload details" tip="One row per person. Open a row to see the activities, with their task, priority, dates and state."
        actions={
          <div className="wl-actions">
            <label className="set-choice"><span>Sort</span>
              <select value={f.sort} onChange={(e) => setF('sort', e.target.value === 'activities' ? '' : e.target.value)} aria-label="Sort">
                {SORTS.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </select>
            </label>
            <button type="button" className="btn sm" onClick={download} disabled={!rows.length}>Download CSV</button>
          </div>
        }>
        {rows.length ? (
          <>
            <div className="tw">
              <table className="wl-table">
                <thead>
                  <tr>
                    <th aria-label="Open" />
                    <th>Owner</th><th>Group</th><th>Role</th>
                    <th className="num">Activities</th><th className="num" data-tip="Owned with others: several people, or a whole group counted per member.">Shared</th><th className="num">Tasks</th><th className="num">Under way</th><th className="num">Upcoming</th>
                    <th className="num">Past finish</th><th className="num">Due 30 days</th><th className="num">Critical / high</th><th className="num">Working days</th><th className="num">Peak</th><th>Next finish</th>
                  </tr>
                </thead>
                <tbody>
                  {pageOf(rows, tablePaging).map((r) => (
                    <Fragment key={r.key}>
                      <tr className={open.has(r.key) ? 'open' : ''}>
                        <td>{r.acts.length > 0 && (
                          <button type="button" className="btn ghost sm wl-open" aria-expanded={open.has(r.key)} aria-label={`${open.has(r.key) ? 'Hide' : 'Show'} the activities of ${r.name}`} onClick={() => toggle(r.key)}>
                            {open.has(r.key) ? '−' : '+'}
                          </button>
                        )}</td>
                        <td className="person"><b>{r.kind !== 'person' ? <span className="t2">{r.name}</span> : r.name}</b>{r.member?.job_title && <span className="sub">{r.member.job_title}</span>}{r.kind === 'group' && <span className="sub">Every member of the group</span>}</td>
                        <td>{r.group && <span className="tag wg">{r.group}</span>}</td>
                        <td>{r.member?.member_type ? TYPE_LABEL[r.member.member_type] : ''}</td>
                        <td className="num"><Num value={r.acts.length} drill={acts(r.name, r.acts)} /></td>
                        <td className="num">{r.shared || ''}</td>
                        <td className="num">{r.tasks}</td>
                        <td className="num">{r.running}</td>
                        <td className="num">{r.upcoming}</td>
                        <td className="num">{r.past}</td>
                        <td className="num">{r.due}</td>
                        <td className="num">{r.urgent}</td>
                        <td className="num">{r.days}</td>
                        <td className={`num${r.peak > HEAVY ? ' bad' : ''}`}>{r.peak}</td>
                        <td className="mono">{r.next ? fmtDate(r.next) : '—'}</td>
                      </tr>
                      {open.has(r.key) && (
                        <tr className="wl-sub">
                          <td />
                          <td colSpan={14}>
                            <table className="wl-acts">
                              <thead><tr><th>Activity</th><th>Ownership</th><th>Task</th><th>Priority</th><th>Stage</th><th>Start</th><th>Finish</th><th className="num">Days</th><th>State</th></tr></thead>
                              <tbody>
                                {[...r.acts].sort((a, b) => a.start_date.localeCompare(b.start_date)).map((a) => {
                                  const st = ACTIVITY_STATES.find((x) => x.key === state.get(a.id)) ?? ACTIVITY_STATES[2];
                                  return (
                                    <tr key={a.id}>
                                      <td><span className="id">{a.code}</span> {a.name}{a.issues.length > 0 && <span className="bad small" data-tip={a.issues.join('\n')}> · check</span>}</td>
                                      <td className="small">{ownershipText(a)}</td>
                                      <td><Link to={`/tasks/${a.task}?tab=activities`}><span className="id">{a.task_code}</span> {a.task_title}</Link></td>
                                      <td><PriorityPill priority={a.task_priority as Priority} compact /></td>
                                      <td><StatusPill status={a.task_status} /></td>
                                      <td className="mono">{fmtDate(a.start_date)}</td>
                                      <td className="mono">{fmtDate(a.finish_date)}</td>
                                      <td className="num">{a.duration_days ?? ''}</td>
                                      <td><span className="wl-state" style={{ ['--c' as string]: st.tone }}>{st.label}</span></td>
                                    </tr>
                                  );
                                })}
                              </tbody>
                            </table>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
            {rows.length > 10 && <Pager count={rows.length} page={tablePaging.page} size={tablePaging.size} onPage={tablePaging.setPage} onSize={tablePaging.setSize} />}
          </>
        ) : <Empty>{filtered ? 'Nobody matches the filters.' : 'No activities have an owner yet.'}</Empty>}
      </Panel>

      {idle.length > 0 && (
        <Panel title="Members without activities" tip="Active members in scope who own no activity shown: available capacity, or people still to involve.">
          <div className="wl-idle">
            {idle.map((m) => (
              <span key={m.id} className="wl-person" data-tip={[m.job_title, TYPE_LABEL[m.member_type ?? 'member']].filter(Boolean).join(' · ')}>
                {m.name} <span className="tag wg">{m.work_group_code}</span>
              </span>
            ))}
          </div>
        </Panel>
      )}
    </div>
  );
}

