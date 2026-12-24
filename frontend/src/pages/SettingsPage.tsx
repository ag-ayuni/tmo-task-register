import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { Link, Navigate } from 'react-router-dom';

import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { useConfirm } from '../components/Confirm';
import { reasonOf, setMessageSeconds, toast, type Message } from '../components/Toasts';
import AuthenticatorSetup from '../components/AuthenticatorSetup';
import { ErrorText, Modal } from '../components/ui';
import { fmtStamp } from '../lib/format';
import { STAGES, type AppStage } from '../lib/stage';

interface Settings {
  mfa_email_enabled: boolean;
  totp_enabled: boolean;
  /** 1.50.5: AUTHENTICATOR_APP_ENABLED=false on the server (local testing). */
  authenticator_off_on_server?: boolean;
  users_without_app: number;
  password_expiry_enabled: boolean;
  password_expiry_days: number;
  password_length_enabled: boolean;
  password_min_length: number;
  password_complexity_enabled: boolean;
  lockout_enabled: boolean;
  lockout_attempts: number;
  lockout_minutes: number;
  lockout_scope: 'account' | 'address';
  app_stage: AppStage;
  idle_timeout_enabled: boolean;
  idle_timeout_minutes: number;
  session_limit_enabled: boolean;
  session_limit_hours: number;
  django_admin_enabled: boolean;
  /** TMO Escalation (1.40): working days before a waiting leader decision is escalated to the TMO. */
  tmo_escalation_days: number;
  /** 1.53: seconds a message after an action stays on screen. */
  message_seconds: number;
  /** "on" / "off" when DJANGO_ADMIN_ENABLED on the server fixes it; "" when this switch decides. */
  django_admin_forced: '' | 'on' | 'off';
  updated_at: string | null;
  updated_by_name: string;
}
type Patch = Partial<Settings>;

/** What each change on this page is called in its message (1.54). */
const SETTING_NAME: Partial<Record<keyof Settings, string>> = {
  totp_enabled: 'Authenticator app at sign-in', mfa_email_enabled: 'Email code at sign-in',
  password_expiry_enabled: 'Password expiry', password_expiry_days: 'Password expiry', password_length_enabled: 'Minimum password length',
  password_min_length: 'Minimum password length', password_complexity_enabled: 'Password complexity', lockout_enabled: 'Account lockout',
  lockout_attempts: 'Failed sign-ins before a lockout', lockout_minutes: 'Lockout time', lockout_scope: 'What a lockout applies to',
  app_stage: 'Application stage', idle_timeout_enabled: 'Sign-out after inactivity', idle_timeout_minutes: 'Sign-out after inactivity',
  session_limit_enabled: 'Longest session', session_limit_hours: 'Longest session', django_admin_enabled: 'Django admin site',
  tmo_escalation_days: 'TMO escalation time', message_seconds: 'Time messages stay on screen',
};
function settingsText(p: Patch, saved: Settings): Message {
  const keys = Object.keys(p) as (keyof Settings)[];
  const name = (keys.length ? SETTING_NAME[keys[0]] : undefined) ?? 'Setting';
  const v = keys.length === 1 ? p[keys[0]] : undefined;
  if (typeof v === 'boolean') return { title: `${name} is ${v ? 'on' : 'off'}`, text: 'The change applies from now on.' };
  if (keys[0] === 'message_seconds') return { title: 'Setting saved', text: `Messages stay on screen for ${saved.message_seconds} seconds, like this one.` };
  return { title: `${name} saved`, text: 'The change applies from now on.' };
}

const with_ = (list: number[], v: number) => (list.includes(v) ? list : [...list, v].sort((a, b) => a - b));
const EXPIRY_DAYS = [60, 90, 180];
const LENGTHS = [8, 10, 12, 14, 16];
const IDLE = [15, 30, 60, 120, 240, 480];
const SESSION = [8, 10, 24, 72, 168];
const LOCK_ATTEMPTS = [3, 5, 10];
const ESCALATION_DAYS = [1, 2, 3, 5, 7, 10, 15, 20, 30];
const MESSAGE_SECONDS = [2, 3, 4, 5, 6, 8, 10, 15];
const LOCK_MINUTES = [15, 60, 1440, 0];
const lockLabel = (m: number) => (m === 0 ? 'Until an administrator unlocks it' : m === 1440 ? '24 hours' : m % 1440 === 0 ? `${m / 1440} days` : m % 60 === 0 ? `${m / 60} ${m === 60 ? 'hour' : 'hours'}` : `${m} minutes`);
const hoursLabel = (h: number) => (h % 24 === 0 && h >= 48 ? `${h / 24} days` : `${h} hours`);
const minutesLabel = (m: number) => (m % 60 === 0 && m >= 60 ? `${m / 60} ${m === 60 ? 'hour' : 'hours'}` : `${m} minutes`);

const ICONS: Record<string, ReactNode> = {
  chat: <path d="M4 5h16v11H9l-5 4z M8 10h8 M8 13h5" />,
  flask: <><path d="M9.5 3.5h5M10.5 3.5v5.2L5.3 18a1.8 1.8 0 0 0 1.6 2.6h10.2a1.8 1.8 0 0 0 1.6-2.6l-5.2-9.3V3.5" /><path d="M7.6 14h8.8" /></>,
  flag: <><path d="M5 21V4" /><path d="M5 4.5h11l-2 4 2 4H5" /></>,
  trash: <><path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13" /><path d="M10 11v5.5M14 11v5.5" /></>,
  code: <><rect x="5" y="10" width="14" height="10" rx="2" /><path d="M8 10V7a4 4 0 018 0v3" /><path d="M12 14v2" /></>,
  phone: <><rect x="6.5" y="2.5" width="11" height="19" rx="2.5" /><path d="M10.5 18.5h3M9.5 10.5l1.8 1.8 3.4-3.6" /></>,
  clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5V12l3 2" /></>,
  key: <><circle cx="8" cy="15" r="4" /><path d="M11 12l8.5-8.5M16 7l2 2M14 9l2 2" /></>,
  ruler: <><rect x="2.5" y="8" width="19" height="8" rx="1.5" /><path d="M6 8v3M9.5 8v4M13 8v3M16.5 8v4" /></>,
  door: <><path d="M14 4H6.5A1.5 1.5 0 005 5.5v13A1.5 1.5 0 006.5 20H14" /><path d="M10 12h10m-3-3l3 3-3 3" /></>,
  shield: <><path d="M12 3l7.5 3v5.5c0 4.6-3.2 8.3-7.5 9.5-4.3-1.2-7.5-4.9-7.5-9.5V6z" /><path d="M9.5 12.5l1.8 1.8 3.4-3.6" /></>,
  console: <><rect x="3" y="4.5" width="18" height="15" rx="2" /><path d="M3 9h18M7 13l2.5 2L7 17M12 17h5" /></>,
  alarm: <><circle cx="12" cy="13" r="7.5" /><path d="M12 9v4.2l2.6 1.6M4.5 4.5 2.5 6.5M19.5 4.5l2 2" /></>,
  lock: <><rect x="5" y="10.5" width="14" height="10" rx="2" /><path d="M8 10.5V7.5a4 4 0 018 0v3" /><path d="M10 15.5h4" /></>,
};

function Switch({ on, onChange, label, disabled }: { on: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <label className="tgl" data-tip={label}>
      <input type="checkbox" role="switch" checked={on} disabled={disabled} onChange={(e) => onChange(e.target.checked)} aria-label={label} />
      <span aria-hidden="true" />
      <b>{on ? 'On' : 'Off'}</b>
    </label>
  );
}

function Card({ icon, title, text, on, onToggle, toggleLabel, disabled, children, state, tone }: {
  icon: string; title: string; text: string; on?: boolean; onToggle?: (v: boolean) => void; toggleLabel?: string; disabled?: boolean; children?: ReactNode; state?: ReactNode; tone?: 'danger';
}) {
  return (
    <section className={`set-card${on === false ? ' off' : ''}${on ? ' on' : ''}${tone ? ` ${tone}` : ''}`}>
      <header>
        <span className="set-ico" aria-hidden="true"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{ICONS[icon]}</svg></span>
        <div className="set-hd">
          <h3>{title}{state}</h3>
          <p>{text}</p>
        </div>
        {onToggle && <Switch on={!!on} onChange={onToggle} label={toggleLabel ?? title} disabled={disabled} />}
      </header>
      {children && <div className="set-body">{children}</div>}
    </section>
  );
}

const SECTION_KEY = 'task-register.settings-open';

/** Which sections are open, remembered in this browser (all closed the first time). */
function useSections() {
  const [open, setOpen] = useState<string[]>(() => {
    try {
      return JSON.parse(localStorage.getItem(SECTION_KEY) ?? '[]') as string[];
    } catch {
      return [];
    }
  });
  const save = (next: string[]) => {
    setOpen(next);
    try {
      localStorage.setItem(SECTION_KEY, JSON.stringify(next));
    } catch {
      // Private window: the choice lasts for this visit only.
    }
  };
  return {
    isOpen: (id: string) => open.includes(id),
    toggle: (id: string, on: boolean) => save(on ? [...new Set([...open, id])] : open.filter((x) => x !== id)),
    all: (on: boolean) => save(on ? SECTION_IDS : []),
  };
}
const SECTION_IDS = ['stage', 'signin', 'passwords', 'lockout', 'signout', 'escalation', 'messages', 'admin', 'sample', 'tasks'];
type Sections = ReturnType<typeof useSections>;

/** One collapsible group of settings: its title and a one-line summary of what is set, then its cards. */
function Section({ id, title, summary, sections, children }: { id: string; title: string; summary: string; sections: Sections; children: ReactNode }) {
  const open = sections.isOpen(id);
  return (
    <section className={`set-sec${open ? ' open' : ''}`}>
      <h2 className="set-sec-h">
        <button type="button" aria-expanded={open} aria-controls={`set-sec-${id}`} onClick={() => sections.toggle(id, !open)}>
          <span className="set-sec-t">{title}</span>
          <span className="set-sec-s">{summary}</span>
          <svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><path d="M3 4.5L6 7.5l3-3" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </button>
      </h2>
      <div id={`set-sec-${id}`} className="set-sec-b" hidden={!open}>{children}</div>
    </section>
  );
}

function Choice({ label, value, options, render, onChange, disabled }: {
  label: string; value: number; options: number[]; render: (n: number) => string; onChange: (n: number) => void; disabled?: boolean;
}) {
  return (
    <label className="set-choice">
      <span>{label}</span>
      <select value={value} disabled={disabled} onChange={(e) => onChange(Number(e.target.value))}>
        {with_(options, value).map((n) => <option key={n} value={n}>{render(n)}</option>)}
      </select>
    </label>
  );
}

/**
 * System settings (administrators): outgoing email, the email code at sign-in, password expiry and length,
 * and the automatic sign-out. Every policy has its own switch; a change is saved at once and recorded in
 * the audit trail (the SMTP server is saved with its own button).
 */
export default function SettingsPage() {
  const { me } = useAuth();
  const client = useQueryClient();
  const confirm = useConfirm();
  const sections = useSections();
  const [appSetup, setAppSetup] = useState(false);
  const q = useQuery({ queryKey: ['system-settings'], queryFn: () => api<Settings>('/api/auth/settings/'), enabled: !!me?.permissions.admin });
  const save = useMutation({
    mutationFn: (body: Patch) => api<Settings>('/api/auth/settings/', { method: 'PATCH', body }),
    onSuccess: (data) => {
      client.setQueryData(['system-settings'], data);
      void client.invalidateQueries({ queryKey: ['auth-config'] });
      void client.invalidateQueries({ queryKey: ['me'] });
    },
    meta: { errorTitle: 'Setting not saved' },
  });
  if (!me?.permissions.admin) return <Navigate to="/" replace />;
  const s = q.data;
  if (!s) return <div className="skel" style={{ height: 420 }} />;
  const adminOn = s.django_admin_forced ? s.django_admin_forced === 'on' : s.django_admin_enabled;
  const set = (p: Patch) => save.mutate(p, {
    onSuccess: (d) => {
      // 1.53: a new message time applies at once here; everyone else gets it at their next page load.
      if (p.message_seconds) setMessageSeconds(d.message_seconds);
      toast.show(settingsText(p, d));
    },
  });

  // The email code at sign-in is no longer set up here (1.35); while it is on, it can still be turned off.
  const turnOffEmailCode = async () => {
    const ok = await confirm({
      title: 'Turn off the email code at sign-in?',
      message: <p>Everyone signs in with the user name and password (and the authenticator app, when it is on).</p>,
      confirmLabel: 'Turn off',
      tone: 'danger',
    });
    if (ok) set({ mfa_email_enabled: false });
  };
  // The authenticator app: the administrator sets up their own first (which also proves the server's clock
  // and the app agree); everyone else is asked to at their next sign-in.
  const turnOnApp = async () => {
    const mine = await api<{ set_up: boolean }>('/api/auth/authenticator/');
    if (!mine.set_up) {
      setAppSetup(true);
      return;
    }
    const ok = await confirm({
      title: 'Turn on the authenticator app at sign-in?',
      message: <p>{`From their next sign-in, everyone enters the code from an authenticator app on their phone. ${s.users_without_app} accounts have not set one up yet: they are shown a QR code to scan at that sign-in. People who sign in with Microsoft are not affected.`}</p>,
      confirmLabel: 'Turn on',
      tone: 'primary',
    });
    if (ok) set({ totp_enabled: true });
  };
  const toggleApp = async (on: boolean) => {
    if (on) {
      try {
        await turnOnApp();
      } catch (e) {
        toast.error(e instanceof Error ? e.message : 'Could not check your authenticator app.', 'Authenticator app not turned on');
      }
      return;
    }
    const ok = await confirm({
      title: 'Turn off the authenticator app at sign-in?',
      message: <p>People without an authenticator app are no longer asked to set one up. Those who already set one up keep being asked for its code (reset it on User access to stop that for one person).</p>,
      confirmLabel: 'Turn off',
      tone: 'danger',
    });
    if (ok) set({ totp_enabled: false });
  };
  const toggleExpiry = async (on: boolean) => {
    if (on && !(await confirm({
      title: 'Turn on password expiry?',
      message: <p>{`Passwords will have to be changed every ${s.password_expiry_days} days. The count starts today for passwords set before, so nobody is asked at once. People who sign in with Microsoft are not affected.`}</p>,
      confirmLabel: 'Turn on', tone: 'primary',
    }))) return;
    set({ password_expiry_enabled: on });
  };

  return (
    <div className="settings">
      <ErrorText error={save.error} />
      <div className="set-tools">
        <button type="button" className="btn sm" onClick={() => sections.all(true)}>Expand all</button>
        <button type="button" className="btn sm" onClick={() => sections.all(false)}>Collapse all</button>
      </div>

      <Section id="stage" title="Project stage" summary={STAGES.find((x) => x.id === s.app_stage)?.label ?? ''} sections={sections}>
        <Card icon="flag" title="Project stage"
          text="Where the application is in its rollout. Everyone sees it beside the page titles, from their next page.">
          <div className="stage-pick" role="radiogroup" aria-label="Project stage">
            {STAGES.map((st) => (
              <button key={st.id} type="button" role="radio" aria-checked={s.app_stage === st.id} disabled={save.isPending}
                className={`stage-opt${s.app_stage === st.id ? ' on' : ''}`} onClick={() => { if (s.app_stage !== st.id) set({ app_stage: st.id }); }}>
                <span className={`dev-tag st-${st.id}`}><i aria-hidden="true" />{st.label}</span>
                <span className="t2">{st.text}</span>
              </button>
            ))}
          </div>
        </Card>
      </Section>

      <Section id="signin" title="Sign-in" summary={s.authenticator_off_on_server ? 'Authenticator app off on this server' : s.totp_enabled ? 'Authenticator app on' : 'Password only'} sections={sections}>
        <Card icon="phone" title="Authenticator app at sign-in" toggleLabel="Authenticator app at sign-in"
          text="Free multi-factor sign-in without any message: after the password (and the email code, when that is on too), people enter the 6-digit code from Microsoft Authenticator or Google Authenticator on their phone. Each person scans a QR code once, at their first sign-in."
          on={s.authenticator_off_on_server ? false : s.totp_enabled} onToggle={(v) => void toggleApp(v)} disabled={save.isPending || !!s.authenticator_off_on_server}>
          {s.authenticator_off_on_server && (
            <p className="set-note warn-text">Switched off on this server (AUTHENTICATOR_APP_ENABLED=false in its .env): nobody is asked for the app’s code, not even people who set one up. Remove the line or leave it empty to let this switch decide.</p>
          )}
          {s.authenticator_off_on_server ? null : s.totp_enabled
            ? <p className="set-note">{s.users_without_app ? `${s.users_without_app} active accounts have not set up their app yet: they will at their next sign-in.` : 'Everyone has set up their app.'}</p>
            : <p className="set-note">Off: only the people who set up an app themselves (account menu › Authenticator app) are asked for its code. When you switch it on, everyone is, and you set up your own app first (if you have not yet), so you know it works.</p>}
          <p className="set-note"><span>Lost phone: reset the person’s app on User access; they set it up again at the next sign-in.</span> <Link to="/users">Open User access</Link></p>
        </Card>
        {appSetup && (
          <AuthenticatorSetup onClose={() => setAppSetup(false)} onDone={() => {
            setAppSetup(false);
            // 1.49.1: the switch was flipped to on to get here, so it is saved on at once (a second confirm
            // that could be missed left it off, and nobody was asked for the code).
            toast('Your next sign-in asks for its code.', 'Your authenticator app is set up');
            set({ totp_enabled: true });
          }} />
        )}
        {s.mfa_email_enabled && (
          <Card icon="code" title="Email code at sign-in" toggleLabel="Email code at sign-in"
            text="On: after the password, a 6-digit code is emailed to the person. It is no longer set up from this page; it uses the server's email settings."
            on onToggle={(v) => { if (!v) void turnOffEmailCode(); }} disabled={save.isPending} />
        )}
      </Section>

      <Section id="passwords" title="Passwords" summary={[
        s.password_length_enabled ? `${s.password_min_length}+ characters` : 'Any length',
        s.password_complexity_enabled ? 'complex' : '',
        s.password_expiry_enabled ? `expire after ${s.password_expiry_days} days` : '',
      ].filter(Boolean).join(', ')} sections={sections}>
        <Card icon="key" title="Password expiry" toggleLabel="Password expiry"
          text="People must choose a new password after a number of days. Until they do, the application only shows the password form."
          on={s.password_expiry_enabled} onToggle={(v) => void toggleExpiry(v)} disabled={save.isPending}>
          <div className="set-row">
            <Choice label="Change the password every" value={s.password_expiry_days} options={EXPIRY_DAYS} render={(n) => `${n} days`} onChange={(n) => set({ password_expiry_days: n })} disabled={save.isPending} />
          </div>
        </Card>
        <Card icon="ruler" title="Minimum password length" toggleLabel="Minimum password length"
          text="New passwords must have at least this many characters. Common passwords, passwords of digits only and passwords like the person's name are refused in any case."
          on={s.password_length_enabled} onToggle={(v) => set({ password_length_enabled: v })} disabled={save.isPending}>
          <div className="set-row">
            <Choice label="At least" value={s.password_min_length} options={LENGTHS} render={(n) => `${n} characters`} onChange={(n) => set({ password_min_length: n })} disabled={save.isPending} />
          </div>
          {!s.password_length_enabled && <p className="set-note warn">Off: no length is required. Not recommended.</p>}
        </Card>
        <Card icon="shield" title="Password complexity" toggleLabel="Password complexity"
          text="New passwords must mix upper-case letters, lower-case letters, numbers and special characters (such as ! # % @). Applies to new passwords; current ones keep working until they are changed."
          on={s.password_complexity_enabled} onToggle={(v) => set({ password_complexity_enabled: v })} disabled={save.isPending}>
          {!s.password_complexity_enabled && <p className="set-note warn">Off: any mix of characters is accepted. Not recommended.</p>}
        </Card>
      </Section>

      <Section id="lockout" title="Failed sign-ins" summary={s.lockout_enabled ? `Lock after ${s.lockout_attempts}, ${lockLabel(s.lockout_minutes).toLowerCase()}` : 'Off'} sections={sections}>
        <Card icon="lock" title="Lock after failed sign-ins" toggleLabel="Lock after failed sign-ins"
          text="After too many wrong passwords or codes, the account is locked, so a password cannot be guessed. The right password is refused too while it is locked."
          on={s.lockout_enabled} onToggle={(v) => set({ lockout_enabled: v })} disabled={save.isPending}>
          <div className="set-row">
            <Choice label="Lock after" value={s.lockout_attempts} options={LOCK_ATTEMPTS} render={(n) => `${n} failed sign-ins`} onChange={(n) => set({ lockout_attempts: n })} disabled={save.isPending} />
            <Choice label="For" value={s.lockout_minutes} options={LOCK_MINUTES} render={lockLabel} onChange={(n) => set({ lockout_minutes: n })} disabled={save.isPending} />
            <label className="set-choice">
              <span>Lock</span>
              <select value={s.lockout_scope} disabled={save.isPending} onChange={(e) => set({ lockout_scope: e.target.value as Settings['lockout_scope'] })}>
                <option value="account">the account, from anywhere</option>
                <option value="address">the account from that address only</option>
              </select>
            </label>
          </div>
          <p className="set-note"><span>Administrators unlock an account at once on User access (Edit, then Password and sign-in, then Unlock).</span> <Link to="/users?filter=locked">See locked accounts</Link></p>
          {s.lockout_scope === 'account' && <p className="set-note">Anyone who knows a user name can lock that account by typing wrong passwords; the administrator unlocks it.</p>}
          {!s.lockout_enabled && <p className="set-note warn">Off: passwords can be guessed without limit. Not recommended.</p>}
        </Card>
      </Section>

      <Section id="signout" title="Automatic sign-out" summary={[
        s.idle_timeout_enabled ? `after ${minutesLabel(s.idle_timeout_minutes)} idle` : '',
        s.session_limit_enabled ? `at most ${hoursLabel(s.session_limit_hours)}` : '',
      ].filter(Boolean).join(', ') || 'Off'} sections={sections}>
        <Card icon="clock" title="Sign out after inactivity" toggleLabel="Sign out after inactivity"
          text="A session ends when nothing has been done in the application for this long."
          on={s.idle_timeout_enabled} onToggle={(v) => set({ idle_timeout_enabled: v })} disabled={save.isPending}>
          <div className="set-row">
            <Choice label="After" value={s.idle_timeout_minutes} options={IDLE} render={minutesLabel} onChange={(n) => set({ idle_timeout_minutes: n })} disabled={save.isPending} />
          </div>
        </Card>
        <Card icon="door" title="Maximum session length" toggleLabel="Maximum session length"
          text="A session ends this long after signing in, however active it is. Closing the browser always ends it."
          on={s.session_limit_enabled} onToggle={(v) => set({ session_limit_enabled: v })} disabled={save.isPending}>
          <div className="set-row">
            <Choice label="Sign out after" value={s.session_limit_hours} options={SESSION} render={hoursLabel} onChange={(n) => set({ session_limit_hours: n })} disabled={save.isPending} />
          </div>
          {!s.session_limit_enabled && !s.idle_timeout_enabled && <p className="set-note warn">Both off: a session lasts until the browser is closed (at most 8 days).</p>}
        </Card>
      </Section>

      <Section id="escalation" title="TMO escalation" summary={`After ${s.tmo_escalation_days} working day${s.tmo_escalation_days === 1 ? '' : 's'}`} sections={sections}>
        <Card icon="alarm" title="Escalation of late leader approvals"
          text="A task waiting for its leader's decision (Direct, Enable or Support), or a link waiting for the other group's leader, moves to the escalation zone of the TMO Escalation page once it has waited longer than this. Working days, Friday and Saturday off.">
          <div className="set-row">
            <Choice label="Escalate after" value={s.tmo_escalation_days} options={ESCALATION_DAYS} render={(n) => `${n} working day${n === 1 ? '' : 's'}`}
              onChange={(n) => set({ tmo_escalation_days: n })} disabled={save.isPending} />
          </div>
          <p className="set-note"><span>A leader's decision waits from the moment the task is set to Ready to include; a link review from the later of the link being added or changed and the task being submitted.</span> <Link to="/approvals">Open TMO Escalation</Link></p>
        </Card>
      </Section>

      <Section id="messages" title="Messages after an action" summary={`${s.message_seconds} seconds on screen`} sections={sections}>
        <Card icon="chat" title="How long messages stay on screen"
          text="After every action a message at the top right says what was done, or what was not done and why. It closes by itself after this time; anyone can close it sooner with ✕. Applies to everyone at their next page load.">
          <div className="set-row">
            <Choice label="Show each message for" value={s.message_seconds} options={MESSAGE_SECONDS} render={(n) => `${n} seconds`}
              onChange={(n) => set({ message_seconds: n })} disabled={save.isPending} />
          </div>
        </Card>
      </Section>

      <Section id="admin" title="Django admin site" summary={adminOn ? `On, at /admin/${s.django_admin_forced ? ' (fixed by the server)' : ''}` : `Off${s.django_admin_forced ? ' (fixed by the server)' : ''}`} sections={sections}>
        <Card icon="console" title="Django admin site" toggleLabel="Django admin site"
          text="The technical administration site of the server framework, at /admin/. Everything people need is in this application, so it is normally off: /admin/ then answers “not found” and no extra sign-in page is open to the internet."
          on={adminOn} onToggle={(v) => set({ django_admin_enabled: v })} disabled={save.isPending || !!s.django_admin_forced}>
          {s.django_admin_forced && (
            <p className="set-note">{`Fixed ${s.django_admin_forced} on the server (DJANGO_ADMIN_ENABLED=${s.django_admin_forced === 'on' ? 'true' : 'false'}). Remove that setting from the server to use this switch.`}</p>
          )}
          {adminOn ? (
            <>
              <p className="set-note"><span>Open it at</span> <a href="/admin/" target="_blank" rel="noopener">/admin/</a><span>. Only administrator accounts can sign in there, with the same password, lockout and audit trail.</span></p>
              <p className="set-note warn">On: the admin sign-in page can be reached from the internet and is reported by security scans. Switch it off again when you are done.</p>
            </>
          ) : <p className="set-note">A change takes effect within a few seconds.</p>}
        </Card>
      </Section>

      <Section id="sample" title="Sample data" summary="Load or remove the sample register" sections={sections}>
        <SampleCard />
      </Section>

      <Section id="tasks" title="Task data" summary="Delete every task for a fresh start" sections={sections}>
        <ResetCard />
      </Section>

      {s.updated_by_name && <p className="hint">{`Last changed by ${s.updated_by_name}, ${fmtStamp(s.updated_at)}. Every change is in the audit trail.`}</p>}
      <p className="hint">If people cannot sign in because of a sign-in code, an administrator on the server can turn it off with <code>python manage.py signin_code off</code> (the authenticator app: <code>python manage.py signin_code off --app</code>; a lost phone: <code>python manage.py signin_code status --reset-app USER</code>).</p>
    </div>
  );
}

interface ResetInfo { counts: { tasks: number; activities: number; partners: number }; confirm_phrase: string }

/**
 * Start the register afresh for the official launch: delete every task with its activities, partner rows
 * Everything else stays. A restore point is kept first; the phrase and the password
 * are asked for.
 */
function ResetCard() {
  const client = useQueryClient();
  const q = useQuery({ queryKey: ['task-reset'], queryFn: () => api<ResetInfo>('/api/register/reset/') });
  const [open, setOpen] = useState(false);
  const c = q.data?.counts;
  return (
    <Card icon="trash" tone="danger" title="Reset task data"
      text="Start the register afresh, for example for the official launch after a trial: every task is deleted with its activities and partner rows. Task numbers start again from 001.">
      <div className="reset-grid">
        <div>
          <h4>Deleted</h4>
          {c ? (
            <ul className="reset-list">
              <li><b>{c.tasks}</b> <span>tasks</span></li>
              <li><b>{c.activities}</b> <span>activities</span></li>
              <li><b>{c.partners}</b> <span>partner rows</span></li>
            </ul>
          ) : <div className="skel" style={{ height: 70 }} />}
        </div>
        <div>
          <h4>Kept</h4>
          <p className="t2">Work groups, directions and sub-objectives, the dropdown lists, group members, user accounts and roles, delegations, these settings, the audit trail and earlier restore points.</p>
        </div>
      </div>
      <p className="set-note"><span>A restore point of all current data is kept first, so the reset can be undone from Backup &amp; restore.</span> <Link to="/backup">Open Backup &amp; restore</Link></p>
      <ErrorText error={q.error} />
      <div>
        <button type="button" className="btn danger" disabled={!c || c.tasks === 0} onClick={() => setOpen(true)}>
          {c && c.tasks === 0 ? 'The register is empty' : 'Reset task data…'}
        </button>
      </div>
      {open && c && q.data && (
        <ResetDialog counts={c} phrase={q.data.confirm_phrase} onClose={() => setOpen(false)} onDone={(point) => {
          setOpen(false);
          // Every page that shows tasks reloads.
          void client.invalidateQueries();
          toast(point ? `Restore point ${point} keeps the data from before.` : 'The register is empty now.', 'Task data reset');
        }} />
      )}
    </Card>
  );
}

function ResetDialog({ counts, phrase, onClose, onDone }: { counts: ResetInfo['counts']; phrase: string; onClose: () => void; onDone: (restorePoint: number | null) => void }) {
  const [typed, setTyped] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const ready = typed.trim().toUpperCase() === phrase && !busy;
  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await api<{ restore_point: number | null }>('/api/register/reset/', { method: 'POST', body: { confirm: typed, password } });
      onDone(r.restore_point);
    } catch (e) {
      setError(e);
      toast.error(reasonOf(e), 'Task data not reset');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal title="Reset task data" onClose={onClose}
      footer={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="button" className="btn danger" disabled={!ready} onClick={() => void run()}>{busy ? 'Resetting…' : 'Delete all tasks'}</button>
      </>}>
      <div className="decide">
        <p className="warn-text">{`This deletes all ${counts.tasks} tasks, ${counts.activities} activities and ${counts.partners} partner rows, for every work group.`}</p>
        <p>A restore point is kept first. Everyone sees an empty register at once; work groups, lists, members and users stay.</p>
        <div className="fld">
          <label htmlFor="reset-phrase">{`Type ${phrase} to confirm`}</label>
          <input id="reset-phrase" autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value)} autoFocus />
        </div>
        <div className="fld">
          <label htmlFor="reset-password">Your password</label>
          <input id="reset-password" type="password" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && ready) void run(); }} />
        </div>
        <ErrorText error={error} />
      </div>
    </Modal>
  );
}

interface SampleInfo { sample_tasks: number; sample_activities: number; real_tasks: number; can_load: boolean; can_remove: boolean }

/**
 * The sample register, for a trial or a demonstration: load it into an empty register, or remove it and
 * keep the real tasks. No user accounts are created or changed.
 */
function SampleCard() {
  const client = useQueryClient();
  const confirm = useConfirm();
  const q = useQuery({ queryKey: ['sample-data'], queryFn: () => api<SampleInfo>('/api/register/sample/') });
  const run = useMutation({
    mutationFn: (action: 'load' | 'remove') => api<SampleInfo & { removed?: number; restore_point?: number | null }>('/api/register/sample/', { method: 'POST', body: { action } }),
    onSuccess: (r, action) => {
      void client.invalidateQueries();
      if (action === 'load') toast(`${r.sample_tasks} sample tasks are in the register for everyone.`, 'Sample data loaded');
      else toast(`${r.removed ?? 0} sample tasks were deleted.${r.restore_point ? ` Restore point ${r.restore_point} keeps them.` : ''}`, 'Sample data removed');
    },
    meta: { errorTitle: 'Sample data not changed' },
  });
  const d = q.data;
  const load = async () => {
    if (await confirm({
      title: 'Load the sample data?',
      message: <p>The sample register (about 55 tasks of all work groups, with their activities, links and decisions) is added for everyone to see. It can be removed again here. No user accounts are created or changed.</p>,
      confirmLabel: 'Load sample data', tone: 'primary',
    })) run.mutate('load');
  };
  const remove = async () => {
    if (!d) return;
    if (await confirm({
      title: 'Remove the sample data?',
      message: <p>{`The ${d.sample_tasks} sample tasks are deleted with their activities and partner rows. ${d.real_tasks ? `The ${d.real_tasks} real tasks stay.` : ''} A restore point is kept first.`}</p>,
      confirmLabel: 'Remove sample data', tone: 'danger',
    })) run.mutate('remove');
  };
  return (
    <Card icon="flask" title="Sample data"
      text="A sample register for trials, training and demonstrations: tasks of every work group with activities, links between groups and leader and TMO decisions. Remove it before real work starts; real tasks are never touched.">
      {d ? (
        <ul className="reset-list sample-counts">
          <li><b>{d.sample_tasks}</b> <span>sample tasks</span></li>
          <li><b>{d.real_tasks}</b> <span>real tasks</span></li>
        </ul>
      ) : <div className="skel" style={{ height: 40 }} />}
      {d && !d.can_load && !d.can_remove && <p className="set-note">The sample can be loaded into an empty register only, because its task numbers (such as ICT-T001) are fixed. To start again with the sample, empty the register first (Task data).</p>}
      <ErrorText error={q.error ?? run.error} />
      <div className="set-acts">
        <button type="button" className="btn pri" disabled={!d?.can_load || run.isPending} onClick={() => void load()}>
          {run.isPending && run.variables === 'load' ? 'Loading…' : 'Load sample data'}
        </button>
        <button type="button" className="btn danger" disabled={!d?.can_remove || run.isPending} onClick={() => void remove()}>
          {run.isPending && run.variables === 'remove' ? 'Removing…' : 'Remove sample data'}
        </button>
      </div>
    </Card>
  );
}
