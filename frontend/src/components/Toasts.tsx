import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react';

/**
 * The message after every action (1.52, redesigned 1.54). Any code can call toast() (what was done),
 * toast.error() (what was not done, and why) or toast.info() (something to know, nothing failed), with a
 * short title: toast('It goes to the TMO now.', 'ICT-T031 approved').
 * The <Toasts /> region shows them at the top right for the seconds set on System settings (3 by default);
 * the bar shows the time left, and it waits while the pointer or the keyboard is on the message.
 * Screen readers announce confirmations politely and errors at once.
 */
export type ToastKind = 'success' | 'error' | 'info';
/** What a mutation's `meta.toast` gives: a sentence, or a title with a sentence under it. */
export type Message = string | { title: string; text?: string };
type Item = { id: number; text: string; kind: ToastKind; title?: string };
const EVENT = 'task-register:toast';
let seq = 0;

const send = (kind: ToastKind, text: string, title?: string) =>
  window.dispatchEvent(new CustomEvent<Item>(EVENT, { detail: { id: ++seq, text, kind, title } }));

export function toast(text: string, title?: string) {
  send('success', text, title);
}
toast.success = (text: string, title?: string) => send('success', text, title);
toast.error = (text: string, title = 'Not done') => send('error', text, title);
toast.info = (text: string, title?: string) => send('info', text, title);
toast.show = (m: Message) => (typeof m === 'string' ? m && send('success', m) : send('success', m.text ?? '', m.title));

/** The reason to show for anything caught: the server's message, or a plain sentence. */
export const reasonOf = (e: unknown, fallback = 'Something went wrong. Try again.') => (e instanceof Error && e.message ? e.message : fallback);

/** Copies a text and says so; says how to copy it by hand when the browser refuses. */
export async function copyText(text: string, what: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    toast(`${what} copied. You can paste it now.`);
    return true;
  } catch {
    toast.error('The browser did not allow copying. Select the text and press Ctrl+C.', 'Not copied');
    return false;
  }
}

/** 1.53: every message stays this long (System settings → Messages after an action; 3 seconds by default). */
let stayMs = 3000;
export function setMessageSeconds(seconds: number | undefined) {
  if (seconds && seconds >= 1) stayMs = Math.round(seconds * 1000);
}

const ICON: Record<ToastKind, string> = { success: 'M5 12.5l4.5 4.5L19 7.5', error: 'M12 6.5v7M12 17.2v.1', info: 'M12 11v6.5M12 6.8v.1' };
const KIND_LABEL: Record<ToastKind, string> = { success: 'Done', error: 'Error', info: 'For your information' };
const LEAVE_MS = 200;

function ToastCard({ item, onGone }: { item: Item; onGone: (id: number) => void }) {
  const [paused, setPaused] = useState(false);
  const [out, setOut] = useState(false);
  const [stay] = useState(stayMs);
  const left = useRef(stay);
  useEffect(() => {
    if (paused || out) return;
    const from = Date.now();
    const t = window.setTimeout(() => setOut(true), left.current);
    return () => {
      window.clearTimeout(t);
      left.current = Math.max(400, left.current - (Date.now() - from));
    };
  }, [paused, out]);
  useEffect(() => {
    if (!out) return;
    const t = window.setTimeout(() => onGone(item.id), LEAVE_MS);
    return () => window.clearTimeout(t);
  }, [out, item.id, onGone]);
  return (
    <div className={`toast toast-${item.kind}${out ? ' out' : ''}${paused ? ' paused' : ''}`} style={{ ['--stay' as string]: `${stay}ms` } as CSSProperties}
      onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)} onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      <span className="t-ico" role="img" aria-label={KIND_LABEL[item.kind]}>
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICON[item.kind]} /></svg>
      </span>
      <span className="t-body">
        {item.title && <b className="t-title">{item.title}</b>}
        {item.text && <span className="t-text">{item.text}</span>}
      </span>
      <button type="button" aria-label="Close this message" onClick={() => setOut(true)}>✕</button>
      <span className="t-bar" aria-hidden="true" />
    </div>
  );
}

export default function Toasts() {
  const [items, setItems] = useState<Item[]>([]);
  useEffect(() => {
    const add = (e: Event) => {
      const item = (e as CustomEvent<Item>).detail;
      // the same message twice in a row (e.g. two quick saves) shows once
      setItems((all) => [...all.filter((i) => i.text !== item.text || i.title !== item.title), item].slice(-4));
    };
    // The connection itself: said once when it drops, and once when it is back.
    const off = () => toast.error('Your changes cannot be saved until the connection is back.', 'You are offline');
    const on = () => toast('You can go on working.', 'You are back online');
    window.addEventListener(EVENT, add);
    window.addEventListener('offline', off);
    window.addEventListener('online', on);
    return () => {
      window.removeEventListener(EVENT, add);
      window.removeEventListener('offline', off);
      window.removeEventListener('online', on);
    };
  }, []);
  const gone = useCallback((id: number) => setItems((all) => all.filter((x) => x.id !== id)), []);
  const card = (i: Item) => <ToastCard key={i.id} item={i} onGone={gone} />;
  return (
    <div className="toasts">
      <div className="toast-stack" role="alert" aria-live="assertive">{items.filter((i) => i.kind === 'error').map(card)}</div>
      <div className="toast-stack" role="status" aria-live="polite">{items.filter((i) => i.kind !== 'error').map(card)}</div>
    </div>
  );
}
