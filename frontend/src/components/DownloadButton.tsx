import { useState, type ReactNode } from 'react';

import { downloadFile } from '../api/client';
import { reasonOf, toast } from './Toasts';

/** Downloads a file the server prepares: busy while it does, then a message says it is saved, or why not (1.54). */
export default function DownloadButton({ path, fallbackName, what, className = 'btn', children, onDone }: {
  path: string;
  fallbackName: string;
  /** What the file is, for the message: "Full backup". */
  what: string;
  className?: string;
  children: ReactNode;
  onDone?: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      const name = await downloadFile(path, fallbackName);
      toast(`${name} is in your downloads folder.`, `${what} downloaded`);
      onDone?.();
    } catch (e) {
      toast.error(reasonOf(e), `${what} not downloaded`);
    } finally {
      setBusy(false);
    }
  };
  return <button type="button" className={className} disabled={busy} onClick={() => void run()}>{busy ? 'Preparing…' : children}</button>;
}
