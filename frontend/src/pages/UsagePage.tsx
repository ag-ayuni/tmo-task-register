import { useQuery } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { Navigate } from 'react-router-dom';

import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { BarChart } from '../components/charts';
import { ClearFilters, Empty, ErrorText, Pager, Panel, Tip } from '../components/ui';
import { fmtAgo, fmtStamp } from '../lib/format';
import { toast } from '../components/Toasts';

interface UsageUser {
  id: number;
  username: string;
  name: string;
  roles: string[];
  groups: string[];
  admin: boolean;
  last_login: string | null;
  last_active: string | null;
  days_active_30: number;
  sign_ins_30: number;
  active_7: boolean;
  active_30: boolean;
  online: boolean;
  online_since: string | null;
  last_request: string | null;
  sessions: number;
}
interface Rate { accounts: number; signed_in_ever: number; active_30: number; adoption_rate: number }
interface Usage {
  generated_at: string;
  period_days: number;
  summary: {
    end_users: number; accounts: number; signed_in_ever: number; never_signed_in: number; adoption_rate: number;
    active_7: number; active_7_rate: number; active_30: number; active_30_rate: number; online_now: number; sign_ins_30: number;
  };
  daily: { date: string; users: number; sign_ins: number }[];
  by_group: (Rate & { code: string; name: string; active_30_rate: number })[];
  by_role: (Rate & { role: string })[];
  users: UsageUser[];
}

const FILTERS = [
  ['all', 'Everyone'], ['online', 'Signed in now'], ['never', 'Never signed in'], ['inactive', 'Not active for 30 days'],
] as const;
type Filter = (typeof FILTERS)[number][0];
const matches = (u: UsageUser, f: Filter) =>
  f === 'all' ? true : f === 'online' ? u.online : f === 'never' ? !u.last_login : !u.active_30;

const pct = (n: number) => `${Number.isInteger(n) ? n : n.toFixed(1)}%`;

/**
 * Usage & adoption (administrators): who is signed in now, when each person last signed in and was last
 * active, and how many of the end users (accounts that are not administrators) use the application.
 */
export default function UsagePage() {
  const { me } = useAuth();
  const q = useQuery({
    queryKey: ['usage'], queryFn: () => api<Usage>('/api/auth/usage/'), enabled: !!me?.permissions.admin,
    refetchInterval: 60_000,
  });
  const [filter, setFilter] = useState<Filter>('all');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(50);
  const rows = useMemo(() => {
    const t = search.trim().toLowerCase();
    return (q.data?.users ?? [])
      .filter((u) => matches(u, filter) && (!t || `${u.name} ${u.username} ${u.groups.join(' ')} ${u.roles.join(' ')}`.toLowerCase().includes(t)))
      .sort((a, b) => Number(b.online) - Number(a.online) || (b.last_active ?? '').localeCompare(a.last_active ?? '') || a.name.localeCompare(b.name));
  }, [q.data, filter, search]);
  if (!me?.permissions.admin) return <Navigate to="/" replace />;
  const d = q.data;
  if (!d) return <>{q.error ? <ErrorText error={q.error} /> : <div className="skel" style={{ height: 420 }} />}</>;
  const s = d.summary;
  const shown = rows.slice((page - 1) * size, page * size);
  const count = (f: Filter) => d.users.filter((u) => matches(u, f)).length;

  return (
    <div className="usage">
      <div className="kpis">
        <Kpi label="Adoption" value={pct(s.adoption_rate)} sub={`${s.signed_in_ever} of ${s.end_users} end users have signed in`}
          tip="End users (active accounts that are not administrators) who have signed in at least once." meter={s.adoption_rate} />
        <Kpi label="Active, last 7 days" value={pct(s.active_7_rate)} sub={`${s.active_7} people`}
          tip="End users who used the application in the last 7 days." meter={s.active_7_rate} />
        <Kpi label="Active, last 30 days" value={pct(s.active_30_rate)} sub={`${s.active_30} people`}
          tip="End users who used the application in the last 30 days." meter={s.active_30_rate} />
        <Kpi label="Signed in now" value={String(s.online_now)} sub={`${s.never_signed_in} end users never signed in`}
          tip="People with a session that has not ended (signed out, timed out, or over the session length)." />
      </div>

      <Panel title="Daily active people" tip="How many different people used the application each day, and how many sign-ins there were. Counted from the day this page was installed."
        actions={<span className="dim small">{`Last ${d.period_days} days · ${s.sign_ins_30} sign-ins`}</span>}>
        <DailyChart daily={d.daily} />
      </Panel>

      <div className="usage-two">
        <Panel title="Adoption by work group" tip="Members of each work group (by their team roles) who have signed in at least once, and who were active in the last 30 days.">
          {d.by_group.length === 0 ? <Empty>No work group has members with an account yet.</Empty> : (
            <div className="tw">
              <table className="usage-rates">
                <thead><tr><th>Work group</th><th className="num">Accounts</th><th>Signed in</th><th className="num">Active (30 days)</th></tr></thead>
                <tbody>
                  {d.by_group.map((g) => (
                    <tr key={g.code}>
                      <td><b>{g.code}</b> <span className="t2">{g.name}</span></td>
                      <td className="num">{g.accounts}</td>
                      <td><Meter value={g.adoption_rate} label={`${g.signed_in_ever} / ${g.accounts}`} /></td>
                      <td className="num">{g.active_30}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
        <Panel title="Adoption by role" tip="A person with several roles counts in each of them.">
          <div className="tw">
            <table className="usage-rates">
              <thead><tr><th>Role</th><th className="num">Accounts</th><th>Signed in</th><th className="num">Active (30 days)</th></tr></thead>
              <tbody>
                {d.by_role.map((r) => (
                  <tr key={r.role}>
                    <td>{r.role}</td>
                    <td className="num">{r.accounts}</td>
                    <td><Meter value={r.adoption_rate} label={`${r.signed_in_ever} / ${r.accounts}`} /></td>
                    <td className="num">{r.active_30}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      </div>

      <Panel title="People" tip="Every active account: when it last signed in and was last active, and how much it was used in the last 30 days. Administrators are included here but not in the adoption figures."
        actions={<button type="button" className="btn sm" onClick={() => downloadCsv(rows)}>Download CSV</button>}>
        <div className="users-bar">
          <input type="search" className="csearch" placeholder="Search name, user name, group or role" aria-label="Search people" value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          <div className="seg" role="group" aria-label="Show">
            {FILTERS.map(([k, label]) => (
              <button key={k} type="button" className={filter === k ? 'on' : ''} aria-pressed={filter === k} onClick={() => { setFilter(k); setPage(1); }}>
                {label} <span className="n">{count(k)}</span>
              </button>
            ))}
          </div>
          <ClearFilters active={!!search || filter !== 'all'} onClear={() => { setSearch(''); setFilter('all'); setPage(1); }} />
        </div>
        {rows.length === 0 ? <Empty>No one matches.</Empty> : (
          <div className="tw">
            <table className="usage-people">
              <thead><tr>
                <th>Person</th><th>Work groups</th><th>Last sign-in</th><th>Last active</th>
                <th className="num">Days active <span className="t2">(30 days)</span></th><th className="num">Sign-ins <span className="t2">(30 days)</span></th><th>Status</th>
              </tr></thead>
              <tbody>
                {shown.map((u) => (
                  <tr key={u.id}>
                    <td><b>{u.name}</b><span className="t2 block">{u.username}</span>
                      <span className="usage-roles">{u.roles.slice(0, 3).map((r) => <span key={r} className="rchip">{r}</span>)}{u.roles.length > 3 && <span className="t2">{`+${u.roles.length - 3}`}</span>}</span></td>
                    <td>{u.groups.join(', ') || '—'}</td>
                    <td>{u.last_login ? <><span>{fmtStamp(u.last_login)}</span><span className="t2 block">{fmtAgo(u.last_login)}</span></> : <span className="t2">Never</span>}</td>
                    <td>{u.last_active ? <><span>{fmtStamp(u.last_active)}</span><span className="t2 block">{fmtAgo(u.last_active)}</span></> : <span className="t2">—</span>}</td>
                    <td className="num">{u.days_active_30}</td>
                    <td className="num">{u.sign_ins_30}</td>
                    <td>
                      {u.online
                        ? <span className="pill" style={{ ['--c' as string]: 'var(--ok)' }} data-tip={u.online_since ? `Since ${fmtStamp(u.online_since)}` : undefined}>{u.sessions > 1 ? `Signed in now (${u.sessions})` : 'Signed in now'}</span>
                        : !u.last_login ? <span className="pill" style={{ ['--c' as string]: 'var(--bad)' }}>Never signed in</span>
                          : u.active_30 ? <span className="pill" style={{ ['--c' as string]: 'var(--accent)' }}>Active</span>
                            : <span className="pill" style={{ ['--c' as string]: 'var(--amber)' }}>Inactive</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pager count={rows.length} page={page} size={size} onPage={setPage} onSize={(n) => { setSize(n); setPage(1); }} />
        <p className="hint">{`Updated ${fmtStamp(d.generated_at)}; refreshes every minute.`}</p>
      </Panel>
    </div>
  );
}

function Kpi({ label, value, sub, tip, meter }: { label: string; value: string; sub: string; tip: string; meter?: number }) {
  return (
    <div className="kpi">
      <span className="kpi-l">{label} <Tip text={tip} /></span>
      <span className="kpi-v">{value}</span>
      {meter !== undefined && <span className="usage-meter" aria-hidden="true"><i style={{ width: `${Math.min(100, meter)}%` }} /></span>}
      <span className="kpi-s">{sub}</span>
    </div>
  );
}

function Meter({ value, label }: { value: number; label: string }) {
  return (
    <span className="usage-bar" title={pct(value)}>
      <span className="usage-meter"><i style={{ width: `${Math.min(100, value)}%` }} /></span>
      <span className="usage-bar-l">{`${pct(value)} · ${label}`}</span>
    </span>
  );
}

/**
 * One bar per day: the people active that day (1.45: the shared bar chart, so the dates read like every
 * other chart: "30 Nov", spaced to fit the width, the full date and the sign-ins in the tooltip).
 */
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
function DailyChart({ daily }: { daily: Usage['daily'] }) {
  const days = daily.map((x) => new Date(`${x.date}T00:00:00`));
  const labels = days.map((d) => `${d.getDate()} ${MONTHS[d.getMonth()]}`);
  return (
    <BarChart
      labels={labels}
      height={220}
      unit="people"
      todayIndex={daily.length - 1}
      series={[{ name: 'People active', color: 'var(--c1)', values: daily.map((x) => x.users) }]}
      fullLabel={(i) => `${WEEKDAYS[days[i].getDay()]} ${labels[i]} ${days[i].getFullYear()} · ${daily[i].sign_ins} sign-ins`}
    />
  );
}

function downloadCsv(rows: UsageUser[]) {
  const head = ['Name', 'User name', 'Work groups', 'Roles', 'Last sign-in', 'Last active', 'Days active (30 days)', 'Sign-ins (30 days)', 'Signed in now'];
  const cell = (v: string | number | boolean | null) => {
    const t = v === null ? '' : String(v);
    // A leading = + - @ would be read as a formula by Excel (CSV injection): prefix it.
    const safe = /^[=+\-@]/.test(t) ? `'${t}` : t;
    return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
  };
  const lines = rows.map((u) => [u.name, u.username, u.groups.join(' '), u.roles.join('; '), u.last_login, u.last_active, u.days_active_30, u.sign_ins_30, u.online ? 'Yes' : 'No'].map(cell).join(','));
  const blob = new Blob([`${String.fromCharCode(0xfeff)}${[head.join(','), ...lines].join('\n')}`], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `task-register-usage-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  toast(`${a.download} is in your downloads folder.`, 'Usage list downloaded');
}
