import { useQuery } from '@tanstack/react-query';
import { useEffect, useState, type FormEvent, type KeyboardEvent } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';

import { api, ApiError, SERVER_WAKING } from '../api/client';
import { useAuth, type MfaChallenge } from '../auth/AuthContext';
import { Logo } from '../components/Brand';
import { ErrorText } from '../components/ui';
import { reasonOf, toast } from '../components/Toasts';

export default function LoginPage() {
  const { me, login, verifyCode, resendCode, sessionEnded } = useAuth();
  // The second step, when the email code is on (Configuration → Security).
  const [challenge, setChallenge] = useState<MfaChallenge | null>(null);
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  // On Render's free plan the server sleeps when idle; the first sign-in waits while it starts.
  const [waking, setWaking] = useState(false);
  useEffect(() => {
    const on = (e: Event) => setWaking(Boolean((e as CustomEvent<boolean>).detail));
    window.addEventListener(SERVER_WAKING, on);
    return () => window.removeEventListener(SERVER_WAKING, on);
  }, []);
  const [show, setShow] = useState(false);
  const [caps, setCaps] = useState(false);
  const capsCheck = (e: KeyboardEvent<HTMLInputElement>) => setCaps(e.getModifierState?.('CapsLock') ?? false);
  const config = useQuery({ queryKey: ['auth-config'], queryFn: () => api<{ mfa_email?: boolean; mfa_app?: boolean }>('/api/auth/csrf/') });

  if (me) return <Navigate to="/" replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const step = await login(username.trim(), password);
      if (step) {
        setPassword('');
        setChallenge(step);
        toast.info(step.method === 'email' || !step.method ? `We sent a code to ${step.email}.` : 'Enter the code from your authenticator app.', 'One more step');
        return;
      }
      navigate('/', { replace: true });
    } catch (err) {
      setError(err);
      toast.error(reasonOf(err), 'Not signed in');
      setPassword(''); // never keep a rejected password in the form
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login">
      {/* Moving light behind the page: soft blobs, a faint grid and the road to 2027 */}
      <div className="login-bg" aria-hidden="true">
        <span className="blob b1" /><span className="blob b2" /><span className="blob b3" />
        <span className="grid-lines" />
      </div>
      <Orbit />
      <div className="login-wrap">
        <section className="login-hero">
          <div className="hero-brand">
            <Logo />
            <span className="eyebrow">Al-Ayuni Investment &amp; Contracting</span>
          </div>
          <h1 className="hero-title">TMO <span>Task Register</span></h1>
          <p className="hero-sub">One register for every work group: tasks, the links between groups, and the Master Plan on the road to 2027.</p>
          <ul className="hero-points">
            <li><b>01</b><span>Describe each task and who it involves</span></li>
            <li><b>02</b><span>Agree partners with other groups</span></li>
            <li><b>03</b><span>Plan, check and follow the Master Plan</span></li>
          </ul>
          <div className="hero-road" aria-hidden="true">
            <span className="road-t">Final Mile to 2027</span>
            <span className="road"><i /><b>2027</b></span>
          </div>
        </section>
        {challenge ? (
          <CodeStep key={challenge.method ?? 'email'} challenge={challenge} verify={verifyCode} resend={resendCode}
            onNext={setChallenge} onDone={() => navigate('/', { replace: true })} onBack={() => { setChallenge(null); setError(null); }} />
        ) : (
        <form method="post" action="/login" autoComplete="off" className="login-card" onSubmit={submit}>
          <span className="card-glow" aria-hidden="true"><i /></span>
          <div>
            <h2>Sign in</h2>
            <p>Sign in to maintain your work group's register and view the Master Plan.</p>
          </div>
          {sessionEnded && !error && <div className="notice-box" role="status">Your session ended after a period without activity. Sign in again to continue.</div>}
          <ErrorText error={error} />
          <div className="fld">
            <label htmlFor="username">User name</label>
            <input id="username" name="username" autoComplete="off" value={username} onChange={(e) => setUsername(e.target.value)} required autoFocus />
          </div>
          <div className="fld">
            <label htmlFor="password">Password</label>
            <div className="pw-wrap">
              <input id="password" name="password" type={show ? 'text' : 'password'} autoComplete="off" value={password}
                onChange={(e) => setPassword(e.target.value)} onKeyUp={capsCheck} onKeyDown={capsCheck} onBlur={() => setCaps(false)} required />
              <button type="button" className="pw-eye" onClick={() => setShow((v) => !v)} aria-pressed={show}
                aria-label={show ? 'Hide password' : 'Show password'} data-tip={show ? 'Hide password' : 'Show password'}>
                <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                  <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" fill="none" stroke="currentColor" strokeWidth="1.7" />
                  <circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" strokeWidth="1.7" />
                  {show && <path d="M4 20 20 4" stroke="currentColor" strokeWidth="1.7" />}
                </svg>
              </button>
            </div>
            {caps && <span className="caps-hint" role="status">Caps Lock is on.</span>}
          </div>
          <button type="submit" className="btn pri block login-go" disabled={busy}>
            {busy ? <span className="spin" aria-hidden="true" /> : null}
            {busy ? (waking ? 'Starting the server…' : 'Signing in…') : 'Sign in'}
          </button>
          {busy && waking && <p className="hint" role="status">The server was idle and is starting up. This can take up to a minute; there is no need to click again.</p>}
          {(config.data?.mfa_email || config.data?.mfa_app) && (
            <p className="hint mfa-hint">
              {config.data.mfa_email && config.data.mfa_app ? 'After your password, we email you a sign-in code, then ask for the code in your authenticator app.'
                : config.data.mfa_email ? 'After your password, we email you a sign-in code.'
                  : 'After your password, enter the code from your authenticator app.'}
            </p>
          )}
          <a className="login-guide" href="/guide" target="_blank" rel="noopener">User guide</a>
          <p className="hint cookie-note">
            Cookies: only two strictly necessary cookies, set when you sign in. One keeps you signed in, the other protects your
            changes against forgery. No tracking or analytics cookies are used.
          </p>
          {import.meta.env.DEV && (
            <p className="hint">Trial users: admin, tmo.officer, ict.team, hcm.team, fin.team, committee.viewer (password in your .env).</p>
          )}
        </form>
        )}
      </div>
    </div>
  );
}

/**
 * The second step of the sign-in: the 6-digit code sent by email, or shown by the authenticator app, or the
 * app's first code while setting it up (QR code and key). It submits by itself once six digits are in
 * (typed, pasted, or filled by the browser), and goes back to the password for another account.
 */
function CodeStep({ challenge, verify, resend, onNext, onDone, onBack }: {
  challenge: MfaChallenge;
  verify: (code: string) => Promise<MfaChallenge | null>;
  resend: () => Promise<MfaChallenge>;
  onNext: (next: MfaChallenge) => void;
  onDone: () => void;
  onBack: () => void;
}) {
  const method = challenge.method ?? 'email';
  const [code, setCode] = useState('');
  const [info, setInfo] = useState(challenge);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [wait, setWait] = useState(challenge.resend_after ?? 0);
  useEffect(() => {
    if (wait <= 0) return;
    const t = window.setTimeout(() => setWait((w) => w - 1), 1000);
    return () => window.clearTimeout(t);
  }, [wait]);
  const go = async (value: string) => {
    if (value.length !== 6 || busy) return;
    setBusy(true);
    setError(null);
    try {
      const next = await verify(value);
      if (next) onNext(next);
      else onDone();
    } catch (err) {
      setError(err);
      toast.error(reasonOf(err), 'Code not accepted');
      setCode('');
      // Too many wrong codes or an expired code: the server ended the attempt; start again.
      const c = err instanceof ApiError ? err.code : undefined;
      if (c === 'too_many' || c === 'expired') window.setTimeout(onBack, 2500);
    } finally {
      setBusy(false);
    }
  };
  const again = async () => {
    setError(null);
    setSent(false);
    try {
      const next = await resend();
      setInfo(next);
      setWait(next.resend_after ?? 30);
      setSent(true);
      toast('Use the code in the latest email.', 'New code sent');
    } catch (err) {
      setError(err);
      toast.error(reasonOf(err), 'Code not sent');
    }
  };
  const field = (
    <div className="fld">
      <label htmlFor="code">{method === 'email' ? 'Sign-in code' : 'Code from the app'}</label>
      <input id="code" className="code-input" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6}
        value={code} autoFocus={method !== 'enroll'} placeholder="······"
        onChange={(e) => { const v = e.target.value.replace(/\D/g, '').slice(0, 6); setCode(v); if (v.length === 6) void go(v); }} />
    </div>
  );
  const submit = (label: string) => (
    <button type="submit" className="btn pri block login-go" disabled={busy || code.length !== 6}>
      {busy ? <span className="spin" aria-hidden="true" /> : null}
      {busy ? 'Checking…' : label}
    </button>
  );
  return (
    <form method="post" className={`login-card code-step${method === 'enroll' ? ' enroll-step' : ''}`} onSubmit={(e) => { e.preventDefault(); void go(code); }}>
      <span className="card-glow" aria-hidden="true"><i /></span>
      <span className="code-ico" aria-hidden="true">
        {method === 'email'
          ? <svg viewBox="0 0 24 24" width="26" height="26"><rect x="3" y="5" width="18" height="14" rx="2.5" fill="none" stroke="currentColor" strokeWidth="1.7" /><path d="M3.8 6.5l8.2 6 8.2-6" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" /></svg>
          : <svg viewBox="0 0 24 24" width="26" height="26"><rect x="6.5" y="2.5" width="11" height="19" rx="2.5" fill="none" stroke="currentColor" strokeWidth="1.7" /><path d="M10.5 18.5h3M9.5 10.5l1.8 1.8 3.4-3.6" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" /></svg>}
      </span>
      {method === 'email' && (
        <div>
          <h2>Check your email</h2>
          <p>We sent a 6-digit code to <b>{info.email}</b></p>
          <p className="t2">{`It is valid for ${info.minutes} minutes.`}</p>
        </div>
      )}
      {method === 'app' && (
        <div>
          <h2>Open your authenticator app</h2>
          <p>Enter the 6-digit code it shows for <b>Al-Ayuni Task Register</b>.</p>
          <p className="t2">The code changes every 30 seconds.</p>
        </div>
      )}
      {method === 'enroll' && (
        <div>
          <h2>Set up your authenticator app</h2>
          <p>Sign-in now also needs a code from an app on your phone. It is free and takes a minute, once.</p>
        </div>
      )}
      <ErrorText error={error} />
      {sent && !error && <div className="notice-box" role="status">A new code is on its way. Use the latest email.</div>}
      {method === 'enroll' ? (
        <ol className="enroll-steps">
          <li><b>Install an authenticator app</b><span>Microsoft Authenticator or Google Authenticator, from the App Store or Google Play. If you already have one, use it.</span></li>
          <li>
            <b>Add an account and scan this code</b>
            <span>In the app: <i>+</i> → <i>Other account</i> (or <i>Scan a QR code</i>).</span>
            <img className="enroll-qr" src={info.qr} alt="QR code to scan with the authenticator app" width={180} height={180} />
            <span className="t2">Can’t scan? Choose “enter a setup key” and type:</span>
            <code className="enroll-key">{info.key}</code>
          </li>
          <li><b>Enter the 6-digit code the app shows</b>{field}</li>
        </ol>
      ) : field}
      {submit(method === 'enroll' ? 'Confirm and sign in' : 'Verify and sign in')}
      <div className="code-links">
        <button type="button" className="dn" onClick={onBack}>Use another account</button>
        {method === 'email' && (wait > 0 ? <span className="t2">{`Send a new code in ${wait} s`}</span>
          : <button type="button" className="dn" onClick={() => void again()}>Send a new code</button>)}
      </div>
      {method === 'app' && <p className="hint">Lost or changed your phone? Ask an administrator to reset your authenticator, then set it up again here.</p>}
    </form>
  );
}

/**
 * The work groups circling the TMO: dots on two slow orbits around the sign-in card. The rings are drawn
 * once; each dot is a tiny element the compositor turns around the centre, so nothing is redrawn while it
 * moves. It stands still for people who prefer reduced motion, and is hidden on small screens.
 */
function Orbit() {
  const dots = [
    ...Array.from({ length: 13 }, (_, i) => ({ a: (i * 360) / 13, r: 47.5, big: i % 4 === 0, kind: 'gold', speed: 140 })),
    ...Array.from({ length: 7 }, (_, i) => ({ a: 20 + (i * 360) / 7, r: 34.2, big: false, kind: 'blue', speed: -95 })),
  ];
  return (
    <div className="login-orbit" aria-hidden="true">
      <svg viewBox="0 0 600 600">
        <circle cx="300" cy="300" r="285" className="ring r1" />
        <circle cx="300" cy="300" r="205" className="ring r2" />
        <circle cx="300" cy="300" r="125" className="ring r3" />
      </svg>
      {dots.map((d, i) => (
        <span key={i} className={`lo-dot ${d.kind}${d.big ? ' big' : ''}`}
          style={{ ['--a' as string]: `${d.a}deg`, ['--r' as string]: `${d.r}cqw`, animationDuration: `${Math.abs(d.speed)}s`, animationDirection: d.speed < 0 ? 'reverse' : 'normal' }} />
      ))}
    </div>
  );
}
