/**
 * Thin fetch wrapper. The session cookie (HttpOnly, never readable here) authenticates every call;
 * unsafe methods send Django's CSRF token. The CSRF cookie is HttpOnly too: the token arrives in the
 * X-CSRFToken response header (or the body of /api/auth/csrf/) and is kept in memory only. Nothing secret
 * is kept in localStorage or sessionStorage (OWASP A07: tokens out of reach of scripts).
 */
export class ApiError extends Error {
  status: number;
  fields: Record<string, string[]>;
  /** Machine-readable reason from the API, e.g. "not_authenticated" or "locked". */
  code?: string;

  constructor(status: number, message: string, fields: Record<string, string[]> = {}, code?: string) {
    super(message);
    this.status = status;
    this.fields = fields;
    this.code = code;
  }
}

/** Fired when the server ends the session (idle or absolute timeout): the app returns to sign-in. */
export const SESSION_ENDED = 'task-register:session-ended';
/** Fired when the server holds the user back until they change their password (expired, or reset). */
export const PASSWORD_REQUIRED = 'task-register:password-required';

/** The CSRF token, in memory only (its cookie is HttpOnly). Set from the X-CSRFToken response header. */
let csrf = '';
const keepToken = (response: Response | null) => {
  const t = response?.headers.get('X-CSRFToken');
  if (t) csrf = t;
};
/**
 * Asks the server for the token. A visitor who has not signed in gets no cookie until this runs, which is
 * only when they submit the sign-in form (no cookies before the person acts).
 */
async function fetchToken(): Promise<string> {
  try {
    const r = await fetch('/api/auth/csrf/?token=1', { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
    keepToken(r);
    if (!csrf && r.ok) {
      const body = (await r.json().catch(() => null)) as { csrf_token?: string } | null;
      if (body?.csrf_token) csrf = body.csrf_token;
    }
  } catch {
    // offline: the request that needed the token reports the problem
  }
  return csrf;
}
async function csrfToken(): Promise<string> {
  return csrf || fetchToken();
}
/** A refused security check (another tab signed in and renewed the token): fetch a fresh one, try once more. */
async function isCsrfRefusal(response: Response | null): Promise<boolean> {
  if (response?.status !== 403) return false;
  const body = (await response.clone().json().catch(() => null)) as { code?: string } | null;
  return body?.code === 'csrf_failed';
}

/** The server's own messages name their field; its generic ones ("This field is required.") get the field's name. */
const GENERIC = /^(This field|Ensure |Invalid|Date has|A valid|Incorrect type|Not a valid|"|Select a valid)/;
const label = (key: string) => {
  const s = key.replace(/_/g, ' ');
  return s.charAt(0).toUpperCase() + s.slice(1);
};

/** Every message in a DRF error value: a list, a nested row ({need: [...]}) or a list of rows. */
function messagesIn(value: unknown, path: string, out: Record<string, string[]>): void {
  if (value == null || value === '') return;
  if (Array.isArray(value)) {
    if (value.every((v) => typeof v !== 'object' || v === null)) {
      const list = value.filter((v) => v != null && v !== '').map(String);
      if (list.length) out[path] = [...(out[path] ?? []), ...list];
      return;
    }
    // Rows of a nested list (partner rows, activities): "Partners, row 2 · Need".
    value.forEach((v, i) => messagesIn(v, `${path}[${i + 1}]`, out));
    return;
  }
  if (typeof value === 'object') {
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) messagesIn(v, path ? `${path}.${k}` : k, out);
    return;
  }
  out[path] = [...(out[path] ?? []), String(value)];
}

/** "partners[2].need" → "Partners, row 2 · Need". */
const pathLabel = (path: string) => path
  .split('.')
  .map((part) => part.replace(/\[(\d+)\]/g, ', row $1'))
  .map(label)
  .join(' · ');

/** What a status means for the person, when the server sent no message of its own. */
const STATUS_TEXT: Record<number, string> = {
  400: 'Some of the information is not valid. Check the form and try again.',
  401: 'Your session has ended. Sign in again.',
  403: 'You do not have permission to do this.',
  404: 'This item no longer exists. It may have been removed: reload the page.',
  409: 'Someone else changed this at the same time. Reload the page and try again.',
  413: 'The file is too large.',
  429: 'Too many attempts in a short time. Wait a minute and try again.',
};

function messageFrom(body: unknown, status: number): { message: string; fields: Record<string, string[]>; code?: string } {
  if (body && typeof body === 'object' && !Array.isArray(body)) {
    const data = body as Record<string, unknown>;
    const code = typeof data.code === 'string' ? data.code : undefined;
    if (typeof data.detail === 'string') return { message: data.detail, fields: {}, code };
    const fields: Record<string, string[]> = {};
    for (const [key, value] of Object.entries(data)) {
      if (key !== 'code') messagesIn(value, key, fields);
    }
    const first = Object.entries(fields)[0];
    if (first) {
      const [path, [text]] = first;
      const plain = path === 'non_field_errors' || path === 'detail' || !GENERIC.test(text);
      return { message: plain && !path.includes('.') && !path.includes('[') ? text : `${pathLabel(path)}: ${text}`, fields, code };
    }
  }
  if (Array.isArray(body) && body.length && typeof body[0] === 'string') return { message: String(body[0]), fields: {} };
  if (STATUS_TEXT[status]) return { message: STATUS_TEXT[status], fields: {} };
  if (status >= 500) return { message: 'The server had a problem. Try again in a moment; if it keeps happening, tell your administrator.', fields: {} };
  return { message: `The request could not be completed (error ${status}).`, fields: {} };
}

/** Fired while the server is being woken up (Render's free plan sleeps when idle); `detail` is true while waiting. */
export const SERVER_WAKING = 'task-register:server-waking';

/** How long to keep trying a request the server cannot answer yet: a sleeping free server takes up to a minute. */
const WAKE_LIMIT_MS = 90_000;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/**
 * True when the reply is not from the API itself: a hosting page ("service waking up", "bad gateway") or a
 * network failure. Such replies are HTML, not JSON, and the request never reached the application.
 */
const notFromApi = (response: Response | null) =>
  !response || [502, 503, 504].includes(response.status)
  // a "loading" page served with 200 while the API starts
  || (response.ok && response.status !== 204 && !(response.headers.get('content-type') ?? '').includes('json'));

const UNREACHABLE = 'The server is not answering yet. If it was idle it may be starting up, which can take a minute. Try again shortly.';

export async function api<T>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = options.method ?? 'GET';
  // Reads and the sign-in steps are safe to repeat; other changes are never sent twice.
  const retry = method === 'GET' || path.startsWith('/api/auth/');
  const started = Date.now();
  let response: Response | null;
  let woke = false;
  let renewed = false;
  for (let attempt = 0; ; attempt++) {
    const headers: Record<string, string> = { Accept: 'application/json' };
    if (options.body !== undefined) headers['Content-Type'] = 'application/json';
    if (method !== 'GET') headers['X-CSRFToken'] = await csrfToken();
    try {
      response = await fetch(path, {
        method,
        headers,
        credentials: 'same-origin',
        body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      });
    } catch {
      response = null; // offline, or the connection was dropped
    }
    keepToken(response);
    if (method !== 'GET' && !renewed && await isCsrfRefusal(response)) {
      // The server refused the request before doing anything, so sending it again is safe.
      renewed = true;
      csrf = '';
      attempt--;
      continue;
    }
    if (response?.status === 204) break;
    if (!notFromApi(response) || !retry || Date.now() - started > WAKE_LIMIT_MS) break;
    woke = true;
    window.dispatchEvent(new CustomEvent(SERVER_WAKING, { detail: true }));
    await sleep(Math.min(2000 * 2 ** attempt, 10_000));
  }
  if (woke) window.dispatchEvent(new CustomEvent(SERVER_WAKING, { detail: false }));
  if (!response) throw new ApiError(0, UNREACHABLE, {}, 'unreachable');
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let body: unknown;
  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    // An HTML page instead of the API's JSON: never show its HTML or a JSON parse error.
    if (notFromApi(response)) throw new ApiError(response.status || 0, UNREACHABLE, {}, 'unreachable');
    throw new ApiError(response.status, `The server answered with a web page instead of data (HTTP ${response.status}). Usually a proxy or address setting: see "Troubleshooting" in docs/render.md.`, {}, 'not_json');
  }
  if (!response.ok) {
    const { message, fields, code } = messageFrom(body, response.status);
    if (code === 'not_authenticated' && !path.startsWith('/api/auth/')) window.dispatchEvent(new Event(SESSION_ENDED));
    if (code === 'password_change_required') window.dispatchEvent(new Event(PASSWORD_REQUIRED));
    throw new ApiError(response.status, message, fields, code);
  }
  return body as T;
}

export function qs(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== '') search.set(key, String(value));
  }
  const s = search.toString();
  return s ? `?${s}` : '';
}

/** POST a multipart form (file uploads). Same CSRF and error handling as api(). */
export async function upload<T>(path: string, form: FormData): Promise<T> {
  const send = async () => fetch(path, {
    method: 'POST',
    headers: { Accept: 'application/json', 'X-CSRFToken': await csrfToken() },
    credentials: 'same-origin',
    body: form,
  });
  let response: Response;
  try {
    response = await send();
  } catch {
    throw new ApiError(0, UNREACHABLE, {}, 'unreachable'); // offline, or the connection was dropped
  }
  keepToken(response);
  if (await isCsrfRefusal(response)) {
    csrf = '';
    response = await send();
    keepToken(response);
  }
  const text = await response.text();
  let body: unknown;
  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    body = undefined;
  }
  if (!response.ok && body === undefined && text && response.status !== 413) throw new ApiError(response.status, UNREACHABLE, {}, 'unreachable');
  if (!response.ok) {
    const { message, fields } = messageFrom(body, response.status === 413 ? 400 : response.status);
    throw new ApiError(response.status, response.status === 413 ? 'The file is too large.' : message, fields);
  }
  return body as T;
}

/**
 * Download a file the API builds (an Excel export, say) and hand it to the browser as a file to save. The
 * server's file name is used when it gives one, and returned for the message.
 */
export async function downloadFile(path: string, fallbackName: string): Promise<string> {
  let response: Response;
  try {
    response = await fetch(path, { credentials: 'same-origin', headers: { Accept: '*/*' } });
  } catch {
    throw new ApiError(0, UNREACHABLE, {}, 'unreachable'); // offline, or the connection was dropped
  }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => undefined);
    const { message, code } = messageFrom(body, response.status);
    if (code === 'not_authenticated') window.dispatchEvent(new Event(SESSION_ENDED));
    throw new ApiError(response.status, message, {}, code);
  }
  const blob = await response.blob();
  const named = /filename="?([^";]+)"?/.exec(response.headers.get('Content-Disposition') ?? '')?.[1];
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = named || fallbackName;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  return a.download;
}
