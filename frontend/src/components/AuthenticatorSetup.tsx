import { useEffect, useRef, useState } from 'react';

import { api } from '../api/client';
import { ErrorText, Modal } from './ui';
import { reasonOf, toast } from './Toasts';

interface SetupInfo { qr: string; key: string; issuer: string; account: string }

/**
 * Set up (or replace) the signed-in person's authenticator app: a QR code and its key, then the first code
 * the app shows. Used from the account menu and on System settings before the switch is turned on.
 */
export default function AuthenticatorSetup({ replacing = false, onClose, onDone }: { replacing?: boolean; onClose: () => void; onDone: () => void }) {
  const [info, setInfo] = useState<SetupInfo | null>(null);
  const [code, setCode] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const started = useRef(false);
  // One new key when the dialog opens (the ref keeps a second effect run from making another).
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    api<SetupInfo>('/api/auth/authenticator/', { method: 'POST' }).then(setInfo, (e: unknown) => { setError(e); toast.error(reasonOf(e), 'Set-up not started'); });
  }, []);
  const confirm = async () => {
    setBusy(true);
    setError(null);
    try {
      await api('/api/auth/authenticator/confirm/', { method: 'POST', body: { code } });
      onDone();
    } catch (e) {
      setError(e);
      toast.error(reasonOf(e), 'Code not accepted');
      setCode('');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal title={replacing ? 'Replace your authenticator app' : 'Set up your authenticator app'} onClose={onClose}
      footer={<>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
        <button type="button" className="btn pri" disabled={code.length !== 6 || busy || !info} onClick={() => void confirm()}>{busy ? 'Checking…' : 'Confirm'}</button>
      </>}>
      <div className="decide app-setup">
        {replacing && <p className="warn-text">The app you use now stops working for the Task Register once you confirm the new one.</p>}
        <p className="t2">Once confirmed, every sign-in to your account asks for the code from this app after your password.</p>
        <ol className="enroll-steps">
          <li><b>Install an authenticator app</b><span>Microsoft Authenticator or Google Authenticator, from the App Store or Google Play. If you already have one, use it.</span></li>
          <li>
            <b>Add an account and scan this code</b>
            <span>In the app: <i>+</i> → <i>Other account</i> (or <i>Scan a QR code</i>).</span>
            {info ? <img className="enroll-qr" src={info.qr} alt="QR code to scan with the authenticator app" width={180} height={180} /> : <div className="skel enroll-qr" />}
            <span className="t2">Can’t scan? Choose “enter a setup key” and type:</span>
            {info && <code className="enroll-key">{info.key}</code>}
          </li>
          <li>
            <b>Enter the 6-digit code the app shows</b>
            <div className="fld">
              <input className="code-input" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} placeholder="······" aria-label="Code from the app"
                onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                onKeyDown={(e) => { if (e.key === 'Enter' && code.length === 6) void confirm(); }} />
            </div>
          </li>
        </ol>
        <ErrorText error={error} />
      </div>
    </Modal>
  );
}
