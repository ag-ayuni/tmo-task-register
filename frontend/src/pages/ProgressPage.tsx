import { useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { useProgress, useProgressDecide, useProgressHistory, useProgressWithdraw } from '../api/queries';
import type { ProgressRow, ProgressUpdate } from '../api/types';
import { HBars, Legend } from '../components/charts';
import { useConfirmWithReason } from '../components/Confirm';
import PriorityPill from '../components/PriorityPill';
import { useScope } from '../components/WorkGroupScope';
import { PROGRESS_STATES as PROGRESS, ProgressCell, progressLabel as label } from '../components/TaskProgress';
import { ClearFilters, Empty, ErrorText, Kpi, Loading, Modal, Panel, useTablePage } from '../components/ui';
import ExtraTags, { ExtraSearch } from '../components/ExtraTags';
import { useAuth } from '../auth/AuthContext';
import { matchesExtra } from '../lib/extraSearch';
import { fmtDate, fmtStamp } from '../lib/format';
import { useEntrance } from '../lib/motion';
import PlanTimeline from '../components/PlanTimeline';
import PlanVsActual from '../components/PlanVsActual';
import { scheduleOf } from '../lib/schedule';
import { FullScreenButton, FullScreenFrame, useFullScreen } from '../components/FullScreen';
import { useRefs } from '../lib/useRefs';

/**
 * Execution tracker (1.41; by activity since 1.43): the tasks in the Master Plan and how far each one is. A task
 * and its activities start "Not started". The Focal Point opens the task (Progress tab) and updates its
 * activities; the task's progress is worked out from them. The TMO approves the change, or rejects it with
 * a reason. Only approved changes show in the plan.
 */

/** What a waiting request changes, against what the plan shows now. */
function ChangeText({ row, u }: { row: ProgressRow; u: ProgressUpdate }) {
  const parts: string[] = [];
  if (row.progress_status !== u.progress_status || row.progress !== u.progress) parts.push(`${row.status_label || label(row.progress)} → ${u.status_label || label(u.progress)}`);
  if (row.progress_percent !== u.progress_percent) parts.push(`${row.progress_percent}% → ${u.progress_percent}%`);
  if (row.actual_start !== u.actual_start) parts.push(`started ${fmtDate(u.actual_start) || '—'}`);
  if (row.actual_finish !== u.actual_finish) parts.push(`finished ${fmtDate(u.actual_finish) || '—'}`);
  const n = u.activities?.length ?? 0;
  if (n) parts.unshift(`${n} activit${n === 1 ? 'y' : 'ies'}`);
  return <span>{parts.join(' · ') || 'Note only'}</span>;
}

/** The activities a change updates: what the plan shows now → what is asked. */
function ActivityChanges({ u }: { u: ProgressUpdate }) {
  if (!u.activities?.length) return null;
  return (
    <ul className="pg-acts">
      {u.activities.map((a) => (
        <li key={a.activity}>
          <span className="id">{a.code}</span> <span className="pg-act-n">{a.name}</span>{' '}
          <span className="pg-act-v">
            {a.before && <>{`${a.before.status_label || label(a.before.progress)} ${a.before.progress_percent}%`} → </>}
            <b>{`${a.status_label || label(a.progress)} ${a.progress_percent}%`}</b>
            {a.actual_start ? ` · started ${fmtDate(a.actual_start)}` : ''}{a.actual_finish ? ` · finished ${fmtDate(a.actual_finish)}` : ''}
          </span>
        </li>
      ))}
    </ul>
  );
}

function History({ row, onClose }: { row: ProgressRow; onClose: () => void }) {
  const h = useProgressHistory(row.id);
  const DECISION = { pending: 'Waiting for the TMO', approved: 'Approved', rejected: 'Rejected', withdrawn: 'Withdrawn' } as const;
  return (
    <Modal title={`Progress history · ${row.code}`} onClose={onClose} footer={<button type="button" className="btn" onClick={onClose}>Close</button>}>
      {!h.data ? <Loading /> : h.data.length ? (
        <ul className="pg-history">
          {h.data.map((u) => (
            <li key={u.id} className={`d-${u.decision}`}>
              <div><b>{u.status_label || label(u.progress)}</b> · {u.progress_percent}%{u.actual_start ? ` · started ${fmtDate(u.actual_start)}` : ''}{u.actual_finish ? ` · finished ${fmtDate(u.actual_finish)}` : ''}</div>
              <ActivityChanges u={u} />
              {u.note && <div className="t2">“{u.note}”</div>}
              <div className="t2 small">{`Asked by ${u.requested_by || '—'}, ${fmtStamp(u.requested_at)} · `}<b>{DECISION[u.decision]}</b>{u.decided_by && u.decision !== 'pending' ? ` by ${u.decided_by}, ${fmtStamp(u.decided_at)}` : ''}{u.decision_note ? `: ${u.decision_note}` : ''}</div>
            </li>
          ))}
        </ul>
      ) : <Empty>No progress change has been asked for yet.</Empty>}
    </Modal>
  );
}

export default function ProgressPage() {
  const { wg } = useScope();
  const { me } = useAuth();
  const canExtra = !!(me?.permissions.tmo || me?.permissions.admin); // 1.52: the TMO and administrators
  const q = useProgress(wg);
  const refs = useRefs();
  const statusList = refs.list('progress_status');
  const statusById = new Map(statusList.map((x) => [x.id, x]));
  const decide = useProgressDecide();
  const withdraw = useProgressWithdraw();
  const confirmWithReason = useConfirmWithReason();
  const root = useRef<HTMLDivElement>(null);
  const [state, setState] = useState('');
  const [search, setSearch] = useState('');
  // 1.50.2: search on the TMO's additional fields (the TMO and administrators only).
  const [extra, setExtra] = useState('');
  const [lateOnly, setLateOnly] = useState(false);
  const navigate = useNavigate();
  const [history, setHistory] = useState<ProgressRow | null>(null);
  // Two views of the tasks (1.47): the standard table, or the visual time line; remembered per browser.
  const [view, setView] = useState<'table' | 'visual'>(() => {
    try { return localStorage.getItem('tr.progress.view') === 'visual' ? 'visual' : 'table'; } catch { return 'table'; }
  });
  const pickView = (v: 'table' | 'visual') => { setView(v); try { localStorage.setItem('tr.progress.view', v); } catch { /* private mode */ } };
  const fs = useFullScreen();
  useEntrance(root, wg, !!q.data);

  const rows = useMemo(() => q.data?.tasks ?? [], [q.data]);
  const waiting = rows.filter((r) => r.pending);
  const needle = search.trim().toLowerCase();
  const shown = rows.filter((r) => (!state || (state === 'pending' ? !!r.pending : state.startsWith('rag-') ? r.schedule === state.slice(4) : state.startsWith('s') ? r.progress_status === Number(state.slice(1)) : r.progress === state))
    && (!lateOnly || r.late_start || r.late_finish)
    && (!needle || `${r.code} ${r.title} ${r.work_group_code}`.toLowerCase().includes(needle))
    && (!canExtra || matchesExtra(r.extra_fields, extra)));
  const waitingPage = useTablePage(waiting, 50);
  const tablePage = useTablePage(shown, 50);
  if (q.error) return <ErrorText error={q.error} />;
  if (!q.data) return <Loading />;
  const { summary: s, can_decide: tmo } = q.data;
  const groups = [...new Set(rows.map((r) => r.work_group_code))].sort();
  const byGroup = groups.map((g) => {
    const mine = rows.filter((r) => r.work_group_code === g);
    // 1.49: weighted by each task's planned duration, like the plan's figures.
    const w = mine.reduce((n, r) => n + r.weight, 0) || 1;
    const avg = mine.reduce((n, r) => n + r.progress_percent * r.weight, 0) / w;
    const dated = mine.filter((r) => r.planned_percent !== null);
    const wp = dated.reduce((n, r) => n + r.weight, 0);
    const plan = wp ? dated.reduce((n, r) => n + (r.planned_percent ?? 0) * r.weight, 0) / wp : null;
    const rag = plan === null ? '' : scheduleOf(Math.round(avg), Math.round(plan), false);
    return {
      key: g,
      label: <><b className="mono">{g}</b> <span className="t2 small">{`${Math.round(avg)}% done`}{plan !== null && <> · {`${Math.round(plan)}% planned`} {rag && <span className={`rag-dot rag-${rag}`} />}</>}</span></>,
      count: mine.length,
      parts: PROGRESS.map((p) => {
        const n = mine.filter((r) => r.progress === p.id).length;
        return { value: n, color: p.tone, tip: `${g} · ${p.label}: ${n}` };
      }),
    };
  });
  const approve = (u: ProgressUpdate) => decide.mutate({ id: u.id, decision: 'approved' });
  const reject = async (r: ProgressRow, u: ProgressUpdate) => {
    const note = await confirmWithReason({
      title: 'Reject this progress change?',
      message: <><p className="confirm-subject">{r.code} – {r.title}</p><p>The plan keeps what it shows now; the group sees your reason.</p></>,
      confirmLabel: 'Reject',
      reason: { label: 'Why', required: true, placeholder: 'For example: the work has not started yet' },
    });
    if (note !== null) decide.mutate({ id: u.id, decision: 'rejected', note });
  };

  return (
    <div className="stack" ref={root}>
      <p className="intro">
        How far each Master Plan task is. The Focal Point updates the activities of a task (Update progress); the task follows
        them, and the TMO approves each change before it shows in the plan.
      </p>
      <div className="kpis">
        <Kpi label="Actual vs planned" value={`${s.average_percent}%`} small={` / ${s.planned_percent}%`}
          sub={<span className={`rag-${s.average_percent - s.planned_percent >= -s.amber_gap ? 'green' : s.average_percent - s.planned_percent >= -s.red_gap ? 'amber' : 'red'} kpi-rag`}>{`${s.average_percent - s.planned_percent >= 0 ? '+' : '−'}${Math.abs(Math.round((s.average_percent - s.planned_percent) * 10) / 10)} pts against the plan`}</span>}
          tip="Actual % done of the plan against the % planned by today, both weighted by each task's planned duration (working days)." />
        <Kpi label="On track · watch · behind" value={<><span className="rag-txt rag-green">{s.on_track}</span> · <span className="rag-txt rag-amber">{s.watch}</span> · <span className="rag-txt rag-red">{s.behind}</span></>}
          sub={`Green within ${s.amber_gap} pts · amber ${s.amber_gap}–${s.red_gap} · red over ${s.red_gap}`}
          tip="Tasks by their gap between actual and planned progress today: green on track or ahead, amber slightly behind, red behind plan." />
                <Kpi label="Late" value={s.late_start + s.late_finish} sub={`${s.late_start} to start · ${s.late_finish} to finish`} tip="Not started after the planned start, or not finished after the planned finish." />
        <Kpi label="Waiting for the TMO" value={s.pending} sub="Progress changes to approve" />
      </div>

      {(tmo || waiting.length > 0) && (
        <Panel className={waiting.length ? 'pg-waiting' : ''} title={`Changes waiting for the TMO${waiting.length ? ` · ${waiting.length}` : ''}`}
          tip="Progress changes the groups asked for. Approved, they show in the plan; rejected, the plan keeps what it shows and the group sees the reason.">
          <ErrorText error={decide.error || withdraw.error} />
          {waiting.length ? (<>
            <div className="tw"><table>
              <thead><tr><th>Task</th><th>Group</th><th>Change</th><th>Note</th><th>Asked by</th><th className="r">{tmo ? 'Decide' : ''}</th></tr></thead>
              <tbody>
                {waitingPage.rows.map((r) => r.pending && (
                  <tr key={r.id}>
                    <td className="wide-cell"><Link to={`/tasks/${r.id}`}><span className="id">{r.code}</span> {r.title}</Link></td>
                    <td><span className="tag wg">{r.work_group_code}</span></td>
                    <td><ChangeText row={r} u={r.pending} /><ActivityChanges u={r.pending} /></td>
                    <td className="t2">{r.pending.note || '—'}</td>
                    <td className="small person">{r.pending.requested_by}<div className="t2">{fmtStamp(r.pending.requested_at)}</div></td>
                    <td className="r nowrap">
                      {tmo ? (
                        <>
                          <button type="button" className="btn sm pri" onClick={() => approve(r.pending as ProgressUpdate)} disabled={decide.isPending}>Approve</button>{' '}
                          <button type="button" className="btn sm danger" onClick={() => void reject(r, r.pending as ProgressUpdate)} disabled={decide.isPending}>Reject</button>
                        </>
                      ) : r.pending.can_withdraw ? (
                        <button type="button" className="btn sm ghost" onClick={() => withdraw.mutate((r.pending as ProgressUpdate).id)}>Withdraw</button>
                      ) : <span className="t2 small">TMO decides</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table></div>
            {waitingPage.pager}</>
          ) : <p className="apv-clear">Nothing waits for the TMO.</p>}
        </Panel>
      )}

      <Panel title="Progress by work group" tip="Each group's tasks in the plan by phase, with their average % done.">
        <HBars rows={byGroup} empty="No task in the plan yet." />
        <Legend items={PROGRESS.map((p) => ({ name: p.label, color: p.tone }))} />
      </Panel>

      <Panel title="Tasks in the plan" tip="Standard: the table of planned and actual dates, progress and changes waiting for the TMO. Visual: the same tasks on a time line, interactive."
        actions={<span className="pg-view-actions"><div className="seg view-seg" role="group" aria-label="View">
              <button type="button" className={view === 'table' ? 'on' : ''} aria-pressed={view === 'table'} onClick={() => pickView('table')}>Standard</button>
              <button type="button" className={view === 'visual' ? 'on' : ''} aria-pressed={view === 'visual'} onClick={() => pickView('visual')}>Visual</button>
            </div><FullScreenButton full={fs.full} onClick={fs.toggle} /></span>}>
        <FullScreenFrame full={fs.full} onExit={fs.exit} title="Execution tracker · tasks in the plan"
          actions={<div className="seg view-seg fs-seg" role="group" aria-label="View">
              <button type="button" className={view === 'table' ? 'on' : ''} aria-pressed={view === 'table'} onClick={() => pickView('table')}>Standard</button>
              <button type="button" className={view === 'visual' ? 'on' : ''} aria-pressed={view === 'visual'} onClick={() => pickView('visual')}>Visual</button>
            </div>}>
          <div className="filters apv-filters">
          <input type="search" placeholder="Search a task or group" value={search} onChange={(e) => { setSearch(e.target.value) }} aria-label="Search" />
          <select value={state} onChange={(e) => { setState(e.target.value) }} aria-label="Progress">
            <option value="">Every status</option>
            {PROGRESS.map((p) => <option key={p.id} value={p.id}>{`${p.label} (any status)`}</option>)}
            {statusList.map((st) => <option key={st.id} value={`s${st.id}`}>{st.value}</option>)}
            <option value="pending">Change waiting for the TMO</option>
            <option value="rag-red">Behind plan (red)</option>
            <option value="rag-amber">Slightly behind (amber)</option>
            <option value="rag-green">On track (green)</option>
          </select>
          <label className="chk-inline"><input type="checkbox" checked={lateOnly} onChange={(e) => { setLateOnly(e.target.checked) }} /><span>Late only</span></label>
          {canExtra && <ExtraSearch value={extra} onChange={setExtra} />}
          <ClearFilters active={!!(search || state || lateOnly || extra)} onClear={() => { setSearch(''); setState(''); setLateOnly(false); setExtra(''); }} />
        </div>
          {view === 'visual' ? (
            <PlanTimeline rows={shown} statuses={statusById} full={fs.full} />
          ) : (<>
        {shown.length ? (
          <>
            <div className="tw"><table>
              <thead><tr><th>Task</th><th>Group</th><th>Progress</th><th>Planned vs actual</th><th>Priority</th><th>Planned</th><th>Actual</th><th>Waiting change</th><th /></tr></thead>
              <tbody>
                {tablePage.rows.map((r) => (
                  <tr key={r.id} className={r.late_start || r.late_finish ? 'pg-late' : undefined}>
                    <td className="wide-cell"><Link to={`/tasks/${r.id}`}><span className="id">{r.code}</span> {r.title}</Link>
                      {r.progress_note && <div className="t2 small">“{r.progress_note}”</div>}
                      {canExtra && extra && <ExtraTags fields={r.extra_fields} query={extra} />}
                      {r.last_decision?.decision === 'rejected' && <div className="bad small">{`Last change rejected: ${r.last_decision.decision_note}`}</div>}
                    </td>
                    <td><span className="tag wg">{r.work_group_code}</span></td>
                    <td><ProgressCell state={r.progress} percent={r.progress_percent} label={r.status_label} alert={!!(r.progress_status && statusById.get(r.progress_status)?.needs_reason)} /></td>
                    <td><PlanVsActual actual={r.progress_percent} planned={r.planned_percent} schedule={r.schedule} /></td>
                    <td><PriorityPill priority={r.priority} compact /></td>
                    <td className="mono small nowrap">{fmtDate(r.planned_start) || '—'} → {fmtDate(r.planned_finish) || '—'}
                      {r.late_start && <div className="bad">Past planned start</div>}
                      {r.late_finish && <div className="bad">Past planned finish</div>}
                    </td>
                    <td className="mono small nowrap">{fmtDate(r.actual_start) || '—'} → {fmtDate(r.actual_finish) || '—'}</td>
                    <td className="small">{r.pending ? <><span className="pg-pending">Waiting</span> <ChangeText row={r} u={r.pending} /></> : <span className="t2">—</span>}</td>
                    <td className="r nowrap">
                      {r.can_request && <button type="button" className="btn sm" onClick={() => navigate(`/tasks/${r.id}?tab=progress`)}>Update progress</button>}{' '}
                      <button type="button" className="btn sm ghost" onClick={() => setHistory(r)}>History</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table></div>
            {tablePage.pager}
          </>
        ) : <Empty>{rows.length ? 'Nothing matches the filters.' : 'No task is in the Master Plan yet. Tasks appear here once the TMO includes them.'}</Empty>}
          </>)}
        </FullScreenFrame>
      </Panel>
      {history && <History row={history} onClose={() => setHistory(null)} />}
    </div>
  );
}
