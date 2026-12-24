import { useState } from 'react';
import { Link } from 'react-router-dom';

import { useDecide, useSaveRequestDates, useWorkMap } from '../api/queries';
import type { WorkItem, WorkMap } from '../api/types';
import DecisionDialog, { DecisionButtons, type DecisionTarget } from '../components/DecisionDialog';
import PriorityPill from '../components/PriorityPill';
import { useScope } from '../components/WorkGroupScope';
import { Empty, ErrorText, Loading, Modal } from '../components/ui';
import { useAddressParams } from '../lib/addressParams';
import { fmtDate, todayIso } from '../lib/format';
import { besides, byPriority, datesText, important, isWork, windowOf } from '../lib/workMap';

/**
 * Work Map (1.59: one simple screen). On the left the tasks to decide, on the right the chosen one: what
 * runs at the same time, with its priority and its place in time, and the decision.
 */
export default function WorkMapPage() {
  const { wg } = useScope();
  const q = useWorkMap(wg);
  if (q.error) return <ErrorText error={q.error} />;
  if (!q.data) return <Loading />;
  return <MapView key={q.data.group.id} data={q.data} />;
}

const FIRST = 12; // tasks shown at first under "Runs at the same time"

function MapView({ data }: { data: WorkMap }) {
  const [params, setParams] = useAddressParams();
  const [find, setFind] = useState('');
  const waiting = data.items.filter((i) => i.stage === 'decide').sort(byPriority);
  const work = data.items.filter((i) => isWork(i) || i.stage === 'decide').sort(byPriority);
  const show = params.get('show') === 'all' || (!params.get('show') && !waiting.length) ? 'all' : 'decide';
  const list = show === 'all' ? work : waiting;
  const needle = find.trim().toLowerCase();
  const rows = needle ? list.filter((i) => `${i.code} ${i.title} ${i.from_group}`.toLowerCase().includes(needle)) : list;
  // Once a task is decided it leaves the list, and the next one is shown.
  const item = rows.find((i) => i.key === params.get('task')) ?? rows[0];
  const go = (to: 'decide' | 'all', task = '') => setParams((p) => {
    p.set('show', to);
    if (task) p.set('task', task);
    else p.delete('task');
    return p;
  });
  const tab = (id: 'decide' | 'all', label: string, n: number) => (
    <button type="button" className={show === id ? 'on' : ''} aria-pressed={show === id} onClick={() => { setFind(''); go(id); }}>{label} <b className="seg-n">{n}</b></button>
  );
  return (
    <div className="wm">
      <aside className="panel wm-side">
        <div className="seg wm-tabs" role="group" aria-label="Tasks to show">{tab('decide', 'To decide', waiting.length)}{tab('all', 'All work', work.length)}</div>
        {list.length > 8 && <input type="search" aria-label="Find a task" placeholder="Find a task" value={find} onChange={(e) => setFind(e.target.value)} />}
        {rows.length ? (
          <ul className="wm-items">
            {rows.map((i) => (
              <li key={i.key}>
                <button type="button" className={i.key === item?.key ? 'on' : ''} aria-pressed={i.key === item?.key} onClick={() => go(show, i.key)}>
                  <span className="wm-line"><b>{i.code}</b><PriorityPill priority={i.priority} compact />{i.source === 'request' && <span className="wm-for">{`For ${i.from_group}`}</span>}</span>
                  <span>{i.title}</span>
                </button>
              </li>
            ))}
          </ul>
        ) : <Empty>{needle ? 'No task found.' : show === 'decide' ? '✓ Nothing waits for a decision.' : 'No open work yet.'}</Empty>}
      </aside>
      {item ? <Chosen key={item.key} item={item} data={data} onPick={(k) => { setFind(''); go('all', k); }} />
        : <section className="panel wm-main"><Empty>Choose a task to see what runs at the same time.</Empty></section>}
    </div>
  );
}

function Chosen({ item: i, data, onPick }: { item: WorkItem; data: WorkMap; onPick: (key: string) => void }) {
  const decide = useDecide();
  const [target, setTarget] = useState<DecisionTarget | null>(null);
  const [planning, setPlanning] = useState(false);
  const pick = (d: string) => {
    if (decide.isPending) return;
    if (d === 'approved') decide.mutate({ kind: i.kind, id: i.id, body: { decision: 'approved' } });
    else setTarget({ kind: i.kind, id: i.id, decision: 'rejected', subject: `${i.code} – ${i.title}`, current: i.kind === 'partner' ? `${i.from_group} asks for: ${i.what || '—'}` : undefined });
  };
  const canPlan = i.kind === 'partner' && data.can_plan && i.stage === 'decide' && !i.covered_by;
  return (
    <section className="panel wm-main">
      <header className="wm-head">
        <div>
          <div className="wm-line"><Link className="id" to={`/tasks/${i.task}`}>{i.code}</Link><PriorityPill priority={i.priority} />{i.source === 'request' && <span className="wm-for">{`For ${i.from_group}`}</span>}</div>
          <h3>{i.title}</h3>
          <p>{datesText(i)}{canPlan && <> <button type="button" className="dn small" onClick={() => setPlanning(true)}>{i.start ? 'Change' : 'Set dates'}</button></>}</p>
          {i.what && <p>{`${i.from_group} needs: ${i.what}`}</p>}
          {i.covered_by && <p>{`Our task ${i.covered_by.code} already does this: no extra work.`}</p>}
        </div>
        <div className="wm-decide">
          {i.can_decide ? <DecisionButtons kinds={['approved', 'rejected']} current="pending" onPick={pick} />
            : <span className="t2">{i.stage === 'decide' ? `Waits for the ${data.group.code} leader` : i.stage === 'preparing' ? 'Draft, not submitted yet' : '✓ Approved'}</span>}
        </div>
      </header>
      <ErrorText error={decide.error} />
      <Together item={i} all={data.items} onPick={onPick} />
      {target && <DecisionDialog target={target} onClose={() => setTarget(null)} />}
      {planning && <DatesDialog item={i} onClose={() => setPlanning(false)} />}
    </section>
  );
}

/** Runs at the same time: the chosen task first, then the others, each with its priority and its bar. */
function Together({ item: i, all, onPick }: { item: WorkItem; all: WorkItem[]; onPick: (key: string) => void }) {
  const [full, setFull] = useState(false);
  if (!i.start || !i.finish) return <Empty>This task has no dates yet, so what runs at the same time is not known.</Empty>;
  const others = besides(i, all);
  const w = windowOf(i.start, i.finish);
  const today = todayIso();
  const lines = (
    <>
      <i className="wm-span" style={{ left: `${w.at(i.start)}%`, width: `${w.at(i.finish, true) - w.at(i.start)}%` }} />
      {today >= w.from && today <= w.to && <i className="wm-today" style={{ left: `${w.at(today)}%` }} />}
    </>
  );
  const row = (x: WorkItem, me = false) => {
    const left = w.at(x.start!);
    return (
      <tr key={x.key} className={me ? 'me' : undefined}>
        <td className="wm-t" data-tip={x.title}>{me ? <b>{x.code}</b> : <button type="button" className="dn id" onClick={() => onPick(x.key)}>{x.code}</button>} <span>{x.title}</span></td>
        <td><PriorityPill priority={x.priority} compact /></td>
        <td className="wm-track">{lines}<i className={`wm-bar ${x.source}`} style={{ left: `${left}%`, width: `${Math.max(1, w.at(x.finish!, true) - left)}%` }} data-tip={`${x.code} – ${x.title}\n${datesText(x)}`} /></td>
      </tr>
    );
  };
  const heavy = important(others);
  return (
    <>
      <div className="wm-title">
        <h4>Runs at the same time</h4>
        <span>{others.length ? `${others.length} other ${others.length === 1 ? 'task' : 'tasks'}${heavy ? `: ${heavy}` : ''}` : 'Nothing else runs in these dates'}</span>
        <ul><li><i className="own" />Our task</li><li><i className="request" />For another group</li>{today >= w.from && today <= w.to && <li><i className="today" />Today</li>}</ul>
      </div>
      <table className="wm-table">
        <thead><tr><th>Task</th><th>Priority</th><th className="wm-axis" aria-label="Timeline">{w.months.map((m) => <span key={m.key} style={{ left: `${m.left}%` }}>{m.label}</span>)}</th></tr></thead>
        <tbody>{row(i, true)}{others.slice(0, full ? undefined : FIRST).map((x) => row(x))}</tbody>
      </table>
      {others.length > FIRST && !full && <button type="button" className="btn sm wm-more" onClick={() => setFull(true)}>{`Show ${others.length - FIRST} more`}</button>}
    </>
  );
}

function DatesDialog({ item, onClose }: { item: WorkItem; onClose: () => void }) {
  const save = useSaveRequestDates();
  const [start, setStart] = useState(item.start ?? '');
  const [finish, setFinish] = useState(item.finish ?? '');
  const bad = !start || !finish || finish < start;
  return (
    <Modal title="When would we do it?" onClose={onClose} footer={<>
      {item.own_dates && <button type="button" className="btn" disabled={save.isPending} onClick={() => save.mutate({ id: item.id, start: null, finish: null }, { onSuccess: onClose })}>Back to their dates</button>}
      <button type="button" className="btn" onClick={onClose}>Cancel</button>
      <button type="button" className="btn pri" disabled={bad || save.isPending} onClick={() => save.mutate({ id: item.id, start, finish }, { onSuccess: onClose })}>{save.isPending ? 'Saving…' : 'Save dates'}</button>
    </>}>
      <div className="decide">
        <p className="decide-subj">{`${item.code} – ${item.title}`}</p>
        <ErrorText error={save.error} />
        <div className="wm-dates">
          <div className="fld"><label htmlFor="wm-start">Start</label><input id="wm-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} autoFocus /></div>
          <div className="fld"><label htmlFor="wm-finish">Finish</label><input id="wm-finish" type="date" value={finish} onChange={(e) => setFinish(e.target.value)} /></div>
        </div>
        {start && finish && finish < start ? <span className="field-error" role="alert">The finish date is before the start date.</span>
          : <span className="hint">{`Only your group sees these dates.${item.start ? ` Now: ${fmtDate(item.start)} to ${fmtDate(item.finish)}.` : ''}`}</span>}
      </div>
    </Modal>
  );
}
