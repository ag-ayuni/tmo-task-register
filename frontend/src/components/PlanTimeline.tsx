import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import type { Lookup, ProgressRow } from '../api/types';
import { fmtDate, todayIso } from '../lib/format';
import { PROGRESS_STATES } from './TaskProgress';
import { SCHEDULE, gapText } from '../lib/schedule';

/**
 * The Execution tracker's visual view (1.47): every Master Plan task on a time line, grouped by work group
 * or by status. The light bar is the planned period, the filled part the % done (coloured by status:
 * amber when the status asks for a reason, red when the task is late), the line the actual start, and the
 * vertical rule today. Hover a bar for the details, click it to open the task's Activities progress; click
 * a status chip to show only that status; a group can be folded.
 */

const DAY = 864e5;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const t = (iso: string) => Date.parse(`${iso}T00:00:00`);

type GroupBy = 'group' | 'status';

export default function PlanTimeline({ rows, statuses, full }: { rows: ProgressRow[]; statuses: Map<number, Lookup>; full?: boolean }) {
  const navigate = useNavigate();
  const [groupBy, setGroupBy] = useState<GroupBy>('group');
  const [phase, setPhase] = useState<string>('');
  const [rag, setRag] = useState<string>('');
  const [folded, setFolded] = useState<Set<string>>(new Set());
  const [hover, setHover] = useState<{ r: ProgressRow; x: number; y: number } | null>(null);

  const dated = rows.filter((r) => r.planned_start && r.planned_finish);
  const undated = rows.length - dated.length;
  const today = t(todayIso());
  const { start, end } = useMemo(() => {
    const times = dated.flatMap((r) => [t(r.planned_start as string), t(r.planned_finish as string)]);
    const lo = Math.min(today, ...times);
    const hi = Math.max(today + 30 * DAY, ...times);
    const s = new Date(lo); s.setDate(1);
    const e = new Date(hi); e.setMonth(e.getMonth() + 1, 1);
    return { start: s.getTime(), end: e.getTime() };
  }, [dated, today]);
  const span = Math.max(DAY, end - start);
  const pct = (ms: number) => `${((ms - start) / span) * 100}%`;
  const months: { at: number; label: string; year: boolean }[] = [];
  for (const d = new Date(start); d.getTime() < end; d.setMonth(d.getMonth() + 1)) {
    months.push({ at: d.getTime(), label: MONTHS[d.getMonth()], year: d.getMonth() === 0 || months.length === 0 });
  }
  const monthYear = (ms: number) => `${new Date(ms).getFullYear()}`;

  const visible = dated.filter((r) => (!phase || r.progress === phase) && (!rag || r.schedule === rag));
  const ragCounts = (['red', 'amber', 'green'] as const).map((k) => ({ k, ...SCHEDULE[k], n: dated.filter((r) => r.schedule === k).length }));
  const counts = PROGRESS_STATES.map((p) => ({ ...p, n: dated.filter((r) => r.progress === p.id).length }));
  const late = dated.filter((r) => r.late_start || r.late_finish).length;
  const keyOf = (r: ProgressRow) => (groupBy === 'group' ? r.work_group_code : r.status_label || PROGRESS_STATES.find((p) => p.id === r.progress)?.label || r.progress);
  const groups = [...new Set(visible.map(keyOf))].sort((a, b) => a.localeCompare(b));

  // 1.49: the bar is coloured by planned against actual: green on track, amber slightly behind, red behind.
  const tone = (r: ProgressRow) => {
    if (r.schedule) return SCHEDULE[r.schedule].tone;
    if (r.late_start || r.late_finish) return 'var(--bad)';
    if (r.progress_status && statuses.get(r.progress_status)?.needs_reason) return 'var(--warn)';
    return PROGRESS_STATES.find((p) => p.id === r.progress)?.tone ?? 'var(--ink3)';
  };
  const toggle = (g: string) => setFolded((f) => { const n = new Set(f); if (n.has(g)) n.delete(g); else n.add(g); return n; });

  return (
    <div className={`pt${full ? ' pt-full' : ''}`}>
      {/* The bar: the planned period; the fill: % done (coloured by planned against actual); the tick: % planned by today. */}
      <div className="pt-bar">
        <div className="seg" role="group" aria-label="Group by">
          <button type="button" className={groupBy === 'group' ? 'on' : ''} onClick={() => setGroupBy('group')}>By work group</button>
          <button type="button" className={groupBy === 'status' ? 'on' : ''} onClick={() => setGroupBy('status')}>By status</button>
        </div>
        <div className="pt-chips" role="group" aria-label="Show a phase">
          <button type="button" className={`pt-chip${!phase ? ' on' : ''}`} onClick={() => setPhase('')}>{`All · ${dated.length}`}</button>
          {counts.map((c) => (
            <button key={c.id} type="button" className={`pt-chip${phase === c.id ? ' on' : ''}`} onClick={() => setPhase(phase === c.id ? '' : c.id)}>
              <i style={{ background: c.tone }} />{`${c.label} · ${c.n}`}
            </button>
          ))}
          {late > 0 && <span className="pt-late-n"><i />{`${late} late`}</span>}
        </div>
        <div className="pt-chips" role="group" aria-label="Planned against actual">
          {ragCounts.map((c) => (
            <button key={c.k} type="button" className={`pt-chip rag-${c.k}${rag === c.k ? ' on' : ''}`} onClick={() => setRag(rag === c.k ? '' : c.k)}>
              <i style={{ background: c.tone }} />{`${c.label} · ${c.n}`}
            </button>
          ))}
        </div>
        {groups.length > 1 && (
          <button type="button" className="btn sm ghost" onClick={() => setFolded(folded.size ? new Set() : new Set(groups))}>{folded.size ? 'Unfold all' : 'Fold all'}</button>
        )}
      </div>

      {visible.length ? (
        <div className="pt-scroll">
          <div className="pt-grid">
            <div className="pt-head">
              <div className="pt-label pt-corner">{groupBy === 'group' ? 'Work group · task' : 'Status · task'}</div>
              <div className="pt-track pt-months">
                {months.map((m) => (
                  <span key={m.at} style={{ left: pct(m.at) }} className={m.year ? 'yr' : undefined}>{m.year ? `${m.label} ${monthYear(m.at)}` : m.label}</span>
                ))}
              </div>
            </div>
            {groups.map((g) => {
              const mine = visible.filter((r) => keyOf(r) === g).sort((a, b) => (a.planned_start ?? '').localeCompare(b.planned_start ?? ''));
              const avg = Math.round(mine.reduce((n, r) => n + r.progress_percent, 0) / mine.length);
              const isFolded = folded.has(g);
              return (
                <section key={g} className="pt-group">
                  <button type="button" className="pt-ghead" aria-expanded={!isFolded} onClick={() => toggle(g)}>
                    <span className="pt-caret" aria-hidden="true">{isFolded ? '▸' : '▾'}</span>
                    <b>{g}</b>
                    <span className="t2 small">{`${mine.length} task${mine.length === 1 ? '' : 's'} · ${avg}% on average`}</span>
                    <span className="pt-gbar" aria-hidden="true"><i style={{ width: `${avg}%` }} /></span>
                  </button>
                  {!isFolded && mine.map((r) => {
                    const s0 = t(r.planned_start as string), s1 = t(r.planned_finish as string) + DAY;
                    const isLate = r.late_start || r.late_finish;
                    return (
                      <div key={r.id} className={`pt-row${isLate ? ' late' : ''}`}>
                        <button type="button" className="pt-label" onClick={() => navigate(`/tasks/${r.id}?tab=progress`)} title={`${r.code} ${r.title}`}>
                          <span className="id">{r.code}</span> <span className="pt-name">{r.title}</span>
                          {r.pending && <span className="pt-dot" aria-label="A change waits for the TMO" />}
                        </button>
                        <div className="pt-track">
                          {months.map((m) => <span key={m.at} className="pt-gl" style={{ left: pct(m.at) }} />)}
                          <button type="button" className="pt-plan" style={{ left: pct(s0), width: `${((s1 - s0) / span) * 100}%`, ['--c' as string]: tone(r) }}
                            onClick={() => navigate(`/tasks/${r.id}?tab=progress`)}
                            onMouseMove={(e) => setHover({ r, x: e.clientX, y: e.clientY })} onMouseLeave={() => setHover(null)}
                            onFocus={(e) => { const b = e.currentTarget.getBoundingClientRect(); setHover({ r, x: b.left + b.width / 2, y: b.top }); }} onBlur={() => setHover(null)}
                            aria-label={`${r.code}: ${r.status_label || r.progress}, ${r.progress_percent}% done, planned ${fmtDate(r.planned_start)} to ${fmtDate(r.planned_finish)}${isLate ? ', late' : ''}`}>
                            <i style={{ width: `${r.progress_percent}%` }} />
                            {r.planned_percent !== null && r.progress !== 'completed' && <span className="pt-pl" style={{ left: `${r.planned_percent}%` }} />}
                            <b>{r.planned_percent !== null && r.progress !== 'completed' ? `${r.progress_percent}% / ${r.planned_percent}%` : `${r.progress_percent}%`}</b>
                          </button>
                          {r.actual_start && <span className="pt-actual" style={{ left: pct(t(r.actual_start)) }} title={`Actual start ${fmtDate(r.actual_start)}`} />}
                        </div>
                      </div>
                    );
                  })}
                </section>
              );
            })}
            <div className="pt-today" style={{ left: `calc(var(--pt-label) + (100% - var(--pt-label)) * ${(today - start) / span})` }}><span>Today</span></div>
          </div>
        </div>
      ) : <p className="apv-clear">{rows.length ? 'No dated task matches.' : 'No task in the plan yet.'}</p>}

      <div className="pt-legend t2 small">
        <span><i className="lg-plan" /> Planned period</span>
        <span><i className="lg-done" style={{ background: 'var(--ok)' }} /> Done: on track</span>
        <span><i className="lg-done" style={{ background: 'var(--warn)' }} /> slightly behind (≤ 15 pts)</span>
        <span><i className="lg-done" style={{ background: 'var(--bad)' }} /> behind plan</span>
        <span><i className="lg-pl" /> Planned % by today</span>
        <span><i className="lg-actual" /> Actual start</span>
        <span><i className="lg-late" /> Late</span>
        <span><i className="lg-dot" /> Change waiting for the TMO</span>
        {undated > 0 && <span>{`${undated} task${undated === 1 ? '' : 's'} without planned dates not shown`}</span>}
      </div>

      {hover && (
        <div className="pt-tip" role="tooltip" style={{ left: hover.x, top: hover.y }}>
          <b><span className="mono">{hover.r.code}</span> {hover.r.title}</b>
          <span>{`${hover.r.status_label || hover.r.progress} · ${hover.r.progress_percent}% done`}</span>
          {hover.r.planned_percent !== null && (
            <span className={`pt-tip-rag rag-${hover.r.schedule}`}>{`Planned by today ${hover.r.planned_percent}% · ${hover.r.schedule ? SCHEDULE[hover.r.schedule as 'green'].label : ''} (${gapText(hover.r.variance)})`}</span>
          )}
          <span>{`Planned ${fmtDate(hover.r.planned_start)} → ${fmtDate(hover.r.planned_finish)}`}</span>
          {hover.r.actual_start && <span>{`Actual ${fmtDate(hover.r.actual_start)} → ${fmtDate(hover.r.actual_finish) || '…'}`}</span>}
          {(hover.r.late_start || hover.r.late_finish) && <span className="bad">{hover.r.late_finish ? 'Past its planned finish' : 'Past its planned start'}</span>}
          {hover.r.pending && <span className="warn">A change waits for the TMO</span>}
          <span className="t2">Click to open its progress</span>
        </div>
      )}
    </div>
  );
}
