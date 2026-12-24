import { Suspense, useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';

import { useAuth } from '../auth/AuthContext';
import { useGovernance, useSystemSummary, useTmoDesk, useApprovals, useProgress } from '../api/queries';
import ActionCenter from './ActionCenter';
import ErrorBoundary from './ErrorBoundary';
import { useRefs } from '../lib/useRefs';
import { stageOf } from '../lib/stage';
import { FinalMile, Logo } from './Brand';
import NavIcon from './NavIcon';
import TableHints from './TableHints';
import UserMenu from './UserMenu';
import { Tip } from './ui';
import { useScope } from './WorkGroupScope';
import { toast } from './Toasts';

/** `sub`: one short line under the page title saying what the page is for. */
export const NAV: { to: string; label: string; sub: string; tip: string; manage?: boolean; admin?: boolean; plan?: boolean; gov?: boolean; audit?: boolean; system?: boolean; tmoDesk?: boolean; approvals?: boolean; progress?: boolean; section?: string }[] = [
  { to: '/', label: 'Overview', sub: 'Where the registers of all work groups stand today.', tip: 'Where the registers stand: readiness, links with other groups, coverage of directions and what is coming up.' },
  { to: '/register', label: 'Task Register', sub: 'Every task a work group owns, as a list or a timeline.', tip: 'The tasks each work group owns, with filters and the automatic check.' },
  { to: '/activities', label: 'Task activities', sub: 'The detailed plans (activities) of big tasks.', tip: 'Sheet 4: the activities of every task, with owners, dates, predecessors, timeline and check.' },
  { to: '/workload', label: 'Workload by owner', sub: 'How the activities are spread over the people who own them.', tip: 'Activities per owner: filters, load by person and by month, work groups, priorities and the details of each person\'s activities.' },
  { to: '/work-map', label: 'Work Map', sub: 'Choose a task, see what runs at the same time, and decide.', tip: "The tasks that wait for a decision, and all the work of the group. Choose one: you see what runs at the same time, with its priority, and approve or reject." },
  { to: '/links', label: 'Links with other groups', sub: 'What we need from other groups, and what they need from us.', tip: "Partner rows: each task names the groups that enable or support it, with what it needs, when, and their task number. They fill themselves from the register; a link is agreed once the partner group's leader approves it and both tasks name each other." },
  { to: '/governance', label: 'Leader approvals', sub: "Approve or reject the group's tasks and the links other groups record with it, and follow what our tasks depend on.", tip: "The work group leader's desk: approve the group's tasks the Focal Point submitted, review what other groups need from it or deliver to it, and see what our own tasks depend on: approved or pending, and for how long.", gov: true },
  { to: '/approvals', label: 'TMO Escalation', sub: 'Decisions waiting too long and Master Plan tasks behind plan: act on them first.', tip: 'Tasks waiting for their leader and links waiting for the other group\'s leader, with the working days waited; past the TMO escalation days they move to the escalation zone.', approvals: true },
  { to: '/tmo-review', label: 'TMO review', sub: 'Tasks their leaders approved, waiting to be included in the Master Plan or sent back.', tip: 'Every Leader Approved task in one place, the longest waiting first: include it in the Master Plan (one by one or several at once) or send it back with a reason. Also the TMO decisions of the last 30 days.', tmoDesk: true },
  { to: '/master-plan', label: 'Master Plan', sub: 'The consolidated plan of all work groups.', tip: 'The consolidated plan of all work groups, with the TMO decisions on Leader Approved tasks and the Gantt view.', plan: true },
  { to: '/progress', label: 'Execution tracker', sub: 'How far each Master Plan task is; every change approved by the TMO.', tip: 'The tasks in the Master Plan: Not started, In progress or Completed, with % done and actual dates. The Focal Point updates the progress and the TMO approves each change before it shows in the plan.', progress: true },
  { to: '/reference-data', label: 'Reference data', sub: 'Work groups, directions, group members and the dropdown lists.', tip: 'Work groups, directions, group members and every dropdown list the register uses.', manage: true, section: 'Administration' },
  { to: '/users', label: 'User access', sub: 'Accounts, their email and their roles.', tip: 'Create accounts, set their email, give or remove roles, reset passwords and unlock accounts.', admin: true, section: 'Administration' },
  { to: '/settings', label: 'System settings', sub: 'Project stage, sign-in, passwords, automatic sign-out, TMO escalation, Django admin site, sample data and task data.', tip: 'The project stage, the authenticator app at sign-in, password rules, the lock after failed sign-ins, the automatic sign-out, the TMO escalation days, the Django admin site, the sample data and the task data, each in its own section.', admin: true, section: 'Administration' },
  { to: '/usage', label: 'Usage & adoption', sub: 'Who is signed in, when each person last signed in, and how many people use the application.', tip: 'Administrators: the people signed in now, every account\'s last sign-in and last activity, the adoption rate of the end users and daily active people.', admin: true, section: 'Administration' },
  { to: '/audit', label: 'Audit trail', sub: 'Everything that happened: who, what, when, from where, before and after.', tip: 'Every change, decision, sign-in, failed sign-in, export and restore, with the values before and after. For tracking and troubleshooting.', audit: true, section: 'Administration' },
  { to: '/system-issues', label: 'System health', sub: 'Errors and security warnings for the administrators.', tip: 'Server errors with their technical details, errors in users\' browsers, and security warnings such as failed sign-ins and lockouts.', system: true, section: 'Administration' },
  { to: '/integrations', label: 'API access', sub: 'Let other systems connect to the REST API with an API client.', tip: 'Create an API client (a client ID and a secret, valid for a set time) for a system such as Power BI or an ERP, give it a new secret, extend it or revoke it. Administrators only.', admin: true, section: 'Administration' },
  { to: '/backup', label: 'Backup & restore', sub: 'Keep a copy of all data, or bring one back.', tip: 'Download a full backup or an Excel copy of all data, restore from a backup, or go back to a restore point.', admin: true, section: 'Administration' },
];

function readMenuState(): boolean {
  try {
    return localStorage.getItem('task-register.menu') === 'hidden';
  } catch {
    return false;
  }
}

export default function Layout() {
  const { me } = useAuth();
  // 1.52: after a restore the app starts again at /?restored=1: say it worked, then tidy the address.
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    if (q.get('restored') !== '1') return;
    toast('The register shows the restored data now.', 'Data restored');
    q.delete('restored');
    window.history.replaceState(null, '', window.location.pathname + (q.toString() ? `?${q}` : '') + window.location.hash);
  }, []);
  // 1.48: every menu count follows the work group chosen in the menu (All work groups: everything the
  // person sees), so the numbers match the page they open.
  const { wg, setWg } = useScope();
  // A leader sees how many decisions wait for them next to Governance.
  const desk = useGovernance(wg, !!me?.permissions.leader);
  const pending = (desk.data?.direct.filter((t) => t.can_decide && t.approval === 'pending').length ?? 0)
    + (desk.data?.links.filter((l) => l.can_review && l.review === 'pending').length ?? 0);
  // Administrators see how many errors are open next to System issues.
  const sys = useSystemSummary(!!me?.permissions.system);
  const issues = sys.data?.open_errors ?? 0;
  // The TMO sees how many Leader Approved tasks wait for them next to TMO review.
  const tmoDesk = useTmoDesk(wg, !!(me?.permissions.tmo || me?.permissions.admin));
  const tmoWaiting = tmoDesk.data?.waiting.length ?? 0;
  const decidesProgress = !!(me?.permissions.tmo || me?.permissions.admin);
  const progressWaiting = useProgress(wg, decidesProgress).data?.summary.pending ?? 0;
  // TMO Escalation (1.46): open to every work group too (scoped to their groups), so Focal Points and
  // leaders see their escalated decisions and late Master Plan tasks; the badge counts both.
  const seesApprovals = !!me;
  const approvals = useApprovals(wg, seesApprovals);
  const escalated = approvals.data?.summary.escalated ?? 0;
  const lateCount = approvals.data?.summary.late ?? 0;
  const refs = useRefs();
  const navigate = useNavigate();
  const location = useLocation();
  const [hidden, setHidden] = useState(readMenuState);
  // Teams choose only among their own work groups; a stored choice of another group is dropped.
  const viewAll = !!me?.permissions.view_all;
  const scopeGroups = viewAll ? refs.groups : refs.groups.filter((g) => (me?.view_groups ?? me?.work_groups ?? []).some((m) => m.id === g.id));
  // 1.44: a team picks only among the work groups assigned to it (no "My work group" catch-all). The Links
  // and Work Map pages always look at one group, so there "All work groups" is not offered either.
  const onLinks = ['/links', '/work-map'].some((p) => location.pathname.startsWith(p));
  const offerAll = viewAll && !onLinks;
  // A group picked only because the Links page needs one is given back ("All work groups") on leaving it.
  const autoPicked = useRef<number | null>(null);
  useEffect(() => {
    if (!refs.ready || !scopeGroups.length) return;
    const valid = wg !== null && scopeGroups.some((g) => g.id === wg);
    if (viewAll && !onLinks && autoPicked.current !== null) {
      if (wg === autoPicked.current) setWg(null);
      autoPicked.current = null;
      return;
    }
    if (wg === null ? !offerAll : !valid) {
      const pick = offerAll ? null : scopeGroups[0].id;
      const auto = viewAll && wg === null && pick !== null;
      if (auto) autoPicked.current = pick;
      setWg(pick, auto);
    }
  }, [offerAll, onLinks, viewAll, wg, refs.ready, scopeGroups, setWg]);
  const current = NAV.find((n) => (n.to === '/' ? location.pathname === '/' : location.pathname.startsWith(n.to)));

  const toggleMenu = () => {
    setHidden((h) => {
      try {
        localStorage.setItem('task-register.menu', h ? 'shown' : 'hidden');
      } catch {
        /* ignore */
      }
      return !h;
    });
  };

  return (
    <div className={`app ${hidden ? 'menu-off' : ''}`}>
      <a className="skip" href="#main">Skip to content</a>
      <aside className="rail">
        <div className="brand">
          <div className="brand-top">
            <Logo />
            <span className="name">
              <span className="tmo">TMO</span>
              <span className="full">Task Register</span>
            </span>
          </div>
          <FinalMile />
        </div>
        <div className="wgsel">
          <label htmlFor="wgSel">
            Work group <Tip text={viewAll ? "Show one work group's register, or all work groups for the program view (not on Work Map and Links with other groups, which always look at one group)." : 'The work groups assigned to you.'} />
          </label>
          <select id="wgSel" value={wg ?? ''} disabled={!offerAll && scopeGroups.length < 2} onChange={(e) => setWg(e.target.value ? Number(e.target.value) : null)}>
            {offerAll && <option value="">All work groups</option>}
            {scopeGroups.map((g) => (
              <option key={g.id} value={g.id}>
                {g.code} – {g.name}{g.task_count !== null ? ` (${g.task_count})` : ''}
              </option>
            ))}
          </select>
        </div>
        <button type="button" className="wgmini" onClick={toggleMenu} data-tip="Selected work group. Click to show the menu.">
          {refs.group(wg)?.code ?? 'ALL'}
        </button>
        <nav className="nav" aria-label="Main">
          {NAV.filter((n) => (!n.manage || me?.permissions.manage_master_data) && (!n.admin || me?.permissions.admin) && (!n.plan || me?.permissions.master_plan) && (!n.gov || me?.permissions.governance) && (!n.audit || me?.permissions.audit) && (!n.system || me?.permissions.system) && (!n.tmoDesk || me?.permissions.tmo || me?.permissions.admin) && (!n.approvals || seesApprovals)).map((n, i, list) => [
            n.section && n.section !== list[i - 1]?.section ? <div key={`s-${n.section}`} className="nav-sec">{n.section}</div> : null,
            <NavLink key={n.to} to={n.to} end={n.to === '/'} data-tip={`${n.label}: ${n.tip}`} aria-label={n.label}>
              <span className="k ico"><NavIcon to={n.to} /></span>
              <span className="lbl">{n.label}</span>
              {n.gov && pending > 0 && <span className="c pend" data-tip={`${pending} waiting for a decision`}>{pending}</span>}
              {n.tmoDesk && tmoWaiting > 0 && <span className="c pend" data-tip={`${tmoWaiting} waiting for the TMO`}>{tmoWaiting}</span>}
              {n.progress && decidesProgress && progressWaiting > 0 && <span className="c pend" data-tip={`${progressWaiting} progress change${progressWaiting === 1 ? '' : 's'} waiting for the TMO`}>{progressWaiting}</span>}
              {n.approvals && escalated + lateCount > 0 && <span className="c esc" data-tip={`${escalated} decision${escalated === 1 ? '' : 's'} escalated · ${lateCount} task${lateCount === 1 ? '' : 's'} late in the Master Plan`}>{escalated + lateCount}</span>}
              {n.system && issues > 0 && <span className="c pend bad" data-tip={`${issues} open errors`}>{issues}</span>}
            </NavLink>,
          ])}
        </nav>
      </aside>
      <main className="main" id="main" tabIndex={-1}>
        <div className="top">
          <div className="ttl">
            <button
              type="button"
              className="btn menu-t"
              onClick={toggleMenu}
              aria-label={hidden ? 'Show menu' : 'Hide menu'}
              aria-expanded={!hidden}
              data-tip={hidden ? 'Show the side menu' : 'Hide the side menu to give the page more room'}
            >
              ☰
            </button>
            <div className="ttl-text">
              <h1>
                {current?.label ?? 'Task'}
                {me?.app_stage && (() => {
                  const st = stageOf(me.app_stage);
                  return <span className={`dev-tag st-${st.id}`} data-tip={st.tip}><i aria-hidden="true" />{st.label}</span>;
                })()}
              </h1>
              {current && <p className="ttl-sub">{current.sub}</p>}
            </div>
          </div>
          <div className="top-actions">
            {/* Everyone with a part in the flow: Focal Points and leaders (create_tasks), delegates, the TMO. */}
            {(me?.permissions.create_tasks || me?.permissions.tmo || me?.permissions.leader) && <ActionCenter />}
            <a className="guide-link" href="/guide" target="_blank" rel="noopener" aria-label="User guide" data-tip="User guide: how to use the application (opens in a new tab)">
              <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M9.6 9.5a2.5 2.5 0 114 2c-.9.6-1.6 1.1-1.6 2.3M12 17h.01" /></svg>
              <span>User guide</span>
            </a>
            {/* 1.50: on the Master Plan, the TMO adds a task straight into the plan. */}
            {(me?.permissions.tmo || me?.permissions.admin) && location.pathname.startsWith('/master-plan') && (
              <button type="button" className="btn pri" id="add-to-plan" onClick={() => navigate('/tasks/new?plan=1')}
                data-tip="Add a task straight into the Master Plan, without the leader's review">
                + Add to Master Plan
              </button>
            )}
            {me?.permissions.create_tasks && !(me.permissions.admin && location.pathname.startsWith('/master-plan')) && (
              <button type="button" className="btn pri" onClick={() => navigate('/tasks/new')}>
                + New task
              </button>
            )}
            <UserMenu />
          </div>
        </div>
        {/* Each page fades in, so moving between pages feels continuous rather than abrupt */}
        <div className="page-in" key={location.pathname}>
          <ErrorBoundary key={location.pathname} where={current?.label ?? location.pathname}>
          <TableHints />
          <Suspense fallback={<div className="route-loading" aria-busy="true"><div className="skel" style={{ height: 120 }} /><div className="skel" style={{ height: 320 }} /></div>}>
            <Outlet />
          </Suspense>
          </ErrorBoundary>
        </div>
      </main>
    </div>
  );
}
