import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Navigate } from 'react-router-dom';

import { api, ApiError } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { useConfirm } from '../components/Confirm';
import { Empty, ErrorText, Field, Loading, Modal, Panel, useTablePage } from '../components/ui';
import { fmtDate, fmtStamp } from '../lib/format';
import { copyText, toast } from '../components/Toasts';

/**
 * API access (1.45, administrators): other systems (Power BI, an ERP, a script) connect to the Task
 * Register's REST API with an API client. The client acts as a user account (never an administrator) and is
 * read only or read and write, for a limited time, optionally from given IP addresses only. The other system
 * exchanges its client ID and secret for a one-hour access token, and sends it as a Bearer token.
 */

interface ApiClientRow {
  id: number;
  name: string;
  description: string;
  client_id: string;
  secret_hint: string;
  user: number;
  user_name: string;
  username: string;
  access: 'read' | 'read_write';
  allowed_ips: string;
  expires_at: string;
  created_at: string;
  created_by: string;
  secret_changed_at: string | null;
  revoked_at: string | null;
  revoked_by: string;
  last_used_at: string | null;
  last_used_ip: string | null;
  state: 'active' | 'expired' | 'revoked';
  client_secret?: string;
}
interface Board { clients: ApiClientRow[]; users: { id: number; name: string; username: string }[]; token_lifetime_seconds: number; max_days: number }

const ACCESS = { read: 'Read only', read_write: 'Read and write' } as const;
const STATE = { active: 'Active', expired: 'Expired', revoked: 'Revoked' } as const;

function addDays(days: number) {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

function Copy({ text, label }: { text: string; label: string }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" className="btn sm ghost" onClick={() => { void copyText(text, 'Text').then((ok) => { if (ok) { setDone(true); setTimeout(() => setDone(false), 1500); } }); }}>
      {done ? 'Copied' : label}
    </button>
  );
}

/** Shown once, right after creating a client or giving it a new secret. */
function SecretDialog({ row, onClose }: { row: ApiClientRow; onClose: () => void }) {
  const origin = window.location.origin;
  const example = `curl -X POST ${origin}/api/integrations/token/ \\\n  -H "Content-Type: application/json" \\\n  -d '{"client_id": "${row.client_id}", "client_secret": "<secret>"}'\n\ncurl ${origin}/api/tasks/ -H "Authorization: Bearer <access_token>"`;
  return (
    <Modal title={`Credentials for ${row.name}`} onClose={onClose} footer={<button type="button" className="btn pri" onClick={onClose}>I have saved the secret</button>}>
      <p className="ak-warn" role="alert"><b>Copy the secret now.</b> It is shown only this once; the Task Register keeps only a fingerprint of it. If it is lost, give the client a new secret.</p>
      <dl className="ak-creds">
        <dt>Client ID</dt><dd><code>{row.client_id}</code> <Copy text={row.client_id} label="Copy" /></dd>
        <dt>Client secret</dt><dd><code>{row.client_secret}</code> <Copy text={row.client_secret ?? ''} label="Copy" /></dd>
      </dl>
      <p className="t2 small">Send them to the other system’s owner through a safe channel, never by plain email or chat.</p>
      <details className="ak-example"><summary>Example</summary><pre>{example}</pre></details>
    </Modal>
  );
}

function CreateDialog({ board, onClose, onCreated }: { board: Board; onClose: () => void; onCreated: (r: ApiClientRow) => void }) {
  const [f, setF] = useState({ name: '', description: '', user: '', access: 'read', expires_on: addDays(90), allowed_ips: '' });
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: () => api<ApiClientRow>('/api/integrations/clients/', { method: 'POST', body: { ...f, user: Number(f.user) } }),
    onSuccess: (r) => { void qc.invalidateQueries({ queryKey: ['api-clients'] }); onCreated(r); toast('Copy its secret now: it is shown only once.', `API client ${r.name} created`); },
    meta: { errorTitle: 'API client not created' },
  });
  const err = (k: string) => (m.error instanceof ApiError ? m.error.fields[k]?.[0] : undefined);
  const valid = f.name.trim() && f.user && f.expires_on;
  return (
    <Modal title="New API client" onClose={onClose} footer={<>
      <button type="button" className="btn" onClick={onClose}>Cancel</button>
      <button type="button" className="btn pri" disabled={!valid || m.isPending} onClick={() => m.mutate()}>{m.isPending ? 'Creating…' : 'Create and show the secret'}</button>
    </>}>
      <ErrorText error={m.error} />
      <div className="fgrid">
        <Field label="Name" req="REQUIRED" htmlFor="ak-name" hint="The system that connects, for example Power BI reports.">
          <input id="ak-name" maxLength={80} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} aria-invalid={!!err('name')} />
          {err('name') && <span className="field-error">{err('name')}</span>}
        </Field>
        <Field label="Acts as" req="REQUIRED" htmlFor="ak-user" hint="Its rights are this account's rights. Use a dedicated account with only what the system needs; never an administrator.">
          <select id="ak-user" value={f.user} onChange={(e) => setF({ ...f, user: e.target.value })} aria-invalid={!!err('user')}>
            <option value="">Choose an account…</option>
            {board.users.map((u) => <option key={u.id} value={u.id}>{`${u.name} (${u.username})`}</option>)}
          </select>
          {err('user') && <span className="field-error">{err('user')}</span>}
        </Field>
        <Field label="Access" req="REQUIRED" htmlFor="ak-access" hint="Read only allows reading (GET) only.">
          <select id="ak-access" value={f.access} onChange={(e) => setF({ ...f, access: e.target.value })}>
            <option value="read">Read only</option>
            <option value="read_write">Read and write</option>
          </select>
        </Field>
        <Field label="Valid until" req="REQUIRED" htmlFor="ak-exp" hint={`At most ${board.max_days} days from today. It can be extended later.`}>
          <div className="ak-exp">
            <input id="ak-exp" type="date" min={addDays(1)} max={addDays(board.max_days)} value={f.expires_on} onChange={(e) => setF({ ...f, expires_on: e.target.value })} aria-invalid={!!err('expires_on')} />
            {[30, 90, 180, 365].map((d) => <button key={d} type="button" className={`btn sm ${f.expires_on === addDays(d) ? 'pri' : 'ghost'}`} onClick={() => setF({ ...f, expires_on: addDays(d) })}>{d === 365 ? '1 year' : `${d} days`}</button>)}
          </div>
          {err('expires_on') && <span className="field-error">{err('expires_on')}</span>}
        </Field>
        <Field label="Allowed IP addresses" req="OPTIONAL" htmlFor="ak-ips" wide hint="Comma-separated. Empty: any address. Recommended for servers with a fixed address.">
          <input id="ak-ips" value={f.allowed_ips} placeholder="For example 10.20.0.15, 10.20.0.16" onChange={(e) => setF({ ...f, allowed_ips: e.target.value })} aria-invalid={!!err('allowed_ips')} />
          {err('allowed_ips') && <span className="field-error">{err('allowed_ips')}</span>}
        </Field>
        <Field label="Description" req="OPTIONAL" htmlFor="ak-desc" wide hint="What it is used for and who owns it.">
          <input id="ak-desc" maxLength={300} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
        </Field>
      </div>
    </Modal>
  );
}

/** Administrators only, like the other administration pages: anyone else goes to the Overview. */
export default function ApiAccessPage() {
  const { me } = useAuth();
  return me?.permissions.admin ? <ApiAccess /> : <Navigate to="/" replace />;
}

function ApiAccess() {
  const qc = useQueryClient();
  const confirm = useConfirm();
  const q = useQuery({ queryKey: ['api-clients'], queryFn: () => api<Board>('/api/integrations/clients/') });
  const [creating, setCreating] = useState(false);
  const [secret, setSecret] = useState<ApiClientRow | null>(null);
  const [extend, setExtend] = useState<ApiClientRow | null>(null);
  const [until, setUntil] = useState('');
  const act = useMutation({
    mutationFn: ({ id, action, body }: { id: number; action: string; body?: unknown }): Promise<ApiClientRow | null> =>
      action === 'delete'
        ? api<null>(`/api/integrations/clients/${id}/`, { method: 'DELETE' })
        : api<ApiClientRow>(`/api/integrations/clients/${id}/${action}/`, { method: 'POST', body }),
    onSuccess: (r, v) => {
      void qc.invalidateQueries({ queryKey: ['api-clients'] });
      if (r?.client_secret) setSecret(r);
      setExtend(null);
      const name = q.data?.clients.find((c) => c.id === v.id)?.name ?? 'API client';
      const done: Record<string, [text: string, title: string]> = {
        'new-secret': ['Copy it now: it is shown only once. The old one no longer works.', `New secret for ${name}`],
        revoke: ['It can no longer connect.', `${name} revoked`],
        delete: ['It is removed from the list.', `${name} deleted`],
        extend: ['It can connect until the new date.', `Expiry date of ${name} saved`],
      };
      toast(...(done[v.action] ?? ['The change is saved.', `${name} updated`]));
    },
    meta: { errorTitle: 'API client not changed' },
  });
  const rows = q.data?.clients ?? [];
  const page = useTablePage(rows, 50);
  if (q.error) return <ErrorText error={q.error} />;
  if (!q.data) return <Loading />;
  const origin = window.location.origin;
  const ask = async (title: string, message: string, label: string, run: () => void) => {
    if (await confirm({ title, message, confirmLabel: label })) run();
  };

  return (
    <div className="stack">
      <p className="intro">
        Let another system (Power BI, an ERP, a script) read or update the Task Register through its REST API. Each API client gets a
        client ID and a secret; the system exchanges them for an access token valid for {Math.round(q.data.token_lifetime_seconds / 60)} minutes
        and sends it with each call. Administrators only.
      </p>
      <Panel title="API clients" actions={<button type="button" className="btn pri sm" onClick={() => setCreating(true)}>+ New API client</button>}>
        <ErrorText error={act.error} />
        {rows.length ? (
          <>
            <div className="tw"><table className="ak-table">
              <thead><tr><th>Name</th><th>Client ID</th><th>Acts as</th><th>Access</th><th>Valid until</th><th>Last used</th><th>Status</th><th className="r">Actions</th></tr></thead>
              <tbody>
                {page.rows.map((c) => (
                  <tr key={c.id} className={c.state !== 'active' ? 'muted' : undefined}>
                    <td><b>{c.name}</b>{c.description && <div className="t2 small">{c.description}</div>}{c.allowed_ips && <div className="t2 small">{`From ${c.allowed_ips}`}</div>}</td>
                    <td className="nowrap"><code className="small">{c.client_id}</code></td>
                    <td className="nowrap">{c.user_name}<div className="t2 small">{c.username}</div></td>
                    <td className="nowrap">{ACCESS[c.access]}</td>
                    <td className="nowrap mono small">{fmtDate(c.expires_at.slice(0, 10))}</td>
                    <td className="nowrap small">{c.last_used_at ? <>{fmtStamp(c.last_used_at)}<div className="t2">{c.last_used_ip}</div></> : <span className="t2">Never</span>}</td>
                    <td><span className={`ak-state ak-${c.state}`}>{STATE[c.state]}</span></td>
                    <td className="r nowrap">
                      {c.state === 'active' && <>
                        <button type="button" className="btn sm ghost" onClick={() => { setExtend(c); setUntil(c.expires_at.slice(0, 10)); }}>Extend</button>
                        <button type="button" className="btn sm ghost" onClick={() => void ask('Give this client a new secret?', `${c.name}: the current secret and every access token stop working now. The system must use the new secret.`, 'New secret', () => act.mutate({ id: c.id, action: 'new-secret' }))}>New secret</button>
                        <button type="button" className="btn sm danger" onClick={() => void ask('Revoke this API client?', `${c.name} can no longer connect, from now on. This cannot be undone.`, 'Revoke', () => act.mutate({ id: c.id, action: 'revoke' }))}>Revoke</button>
                      </>}
                      {c.state !== 'active' && <button type="button" className="btn sm ghost" onClick={() => void ask('Delete this API client?', `${c.name} is removed from the list. The audit trail keeps its history.`, 'Delete', () => act.mutate({ id: c.id, action: 'delete' }))}>Delete</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table></div>
            {page.pager}
          </>
        ) : <Empty>No API client yet. Create one for each system that connects.</Empty>}
      </Panel>

      <Panel title="How a system connects">
        <ol className="ak-steps">
          <li>Ask for an access token with the client ID and secret: <code>POST {origin}/api/integrations/token/</code> with <code>{'{"client_id": "…", "client_secret": "…"}'}</code>.</li>
          <li>Send the token with every call: <code>Authorization: Bearer &lt;access_token&gt;</code>, for example <code>GET {origin}/api/tasks/</code>.</li>
          <li>When the token expires (401), ask for a new one. Everything is HTTPS; secrets and tokens are stored only as fingerprints.</li>
        </ol>
        <p className="t2 small">An API client has the rights of the account it acts as, cannot sign in to the app, and cannot reach the account and API access endpoints. Every creation, new secret, extension and revocation is in the audit trail.</p>
      </Panel>

      {creating && <CreateDialog board={q.data} onClose={() => setCreating(false)} onCreated={(r) => { setCreating(false); setSecret(r); }} />}
      {secret && <SecretDialog row={secret} onClose={() => setSecret(null)} />}
      {extend && (
        <Modal title={`Extend ${extend.name}`} onClose={() => setExtend(null)} footer={<>
          <button type="button" className="btn" onClick={() => setExtend(null)}>Cancel</button>
          <button type="button" className="btn pri" disabled={!until || act.isPending} onClick={() => act.mutate({ id: extend.id, action: 'extend', body: { expires_on: until } })}>Save</button>
        </>}>
          <Field label="Valid until" req="REQUIRED" htmlFor="ak-until" hint={`At most ${q.data.max_days} days from today.`}>
            <input id="ak-until" type="date" min={addDays(1)} max={addDays(q.data.max_days)} value={until} onChange={(e) => setUntil(e.target.value)} />
          </Field>
          <ErrorText error={act.error} />
        </Modal>
      )}
    </div>
  );
}
