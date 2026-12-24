import { createContext, useContext, useState, type ReactNode } from 'react';

/** The work group selected in the side menu (null = all work groups). */
const ScopeContext = createContext<{ wg: number | null; setWg: (id: number | null, temporary?: boolean) => void } | null>(null);

const KEY = 'task-register.work-group';

function readStored(): number | null {
  try {
    const v = localStorage.getItem(KEY);
    return v ? Number(v) : null;
  } catch {
    return null;
  }
}

export function WorkGroupScopeProvider({ children }: { children: ReactNode }) {
  const [wg, setWgState] = useState<number | null>(readStored);
  // temporary (1.53.1): picked by a page that needs one group, not by the person: not kept for the next visit.
  const setWg = (id: number | null, temporary = false) => {
    setWgState(id);
    if (temporary) return;
    try {
      if (id) localStorage.setItem(KEY, String(id));
      else localStorage.removeItem(KEY);
    } catch {
      /* storage unavailable: keep the choice in memory only */
    }
  };
  return <ScopeContext.Provider value={{ wg, setWg }}>{children}</ScopeContext.Provider>;
}

export function useScope() {
  const v = useContext(ScopeContext);
  if (!v) throw new Error('useScope must be used inside WorkGroupScopeProvider');
  return v;
}
