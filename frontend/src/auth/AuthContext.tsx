import { QueryClient, useQuery, useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { api, ApiError, PASSWORD_REQUIRED, SESSION_ENDED } from '../api/client';
import type { Me } from '../api/types';
import { reasonOf, setMessageSeconds, toast } from '../components/Toasts';

interface AuthValue {
  me: Me | null;
  loading: boolean;
  /** Signs in; when the email code is on, resolves to the challenge instead and verifyCode() finishes. */
  login: (username: string, password: string) => Promise<MfaChallenge | null>;
  /** Finishes the sign-in, or resolves to the next step (the authenticator app after the email code). */
  verifyCode: (code: string) => Promise<MfaChallenge | null>;
  resendCode: () => Promise<MfaChallenge>;
  logout: () => Promise<boolean>;
  /** True after the server ended the session (inactivity or the daily limit), until the next sign-in. */
  sessionEnded: boolean;
  /** Mirrors the server rule, to show or hide edit controls. The server always decides. */
  canEditGroup: (workGroupCode: string, status?: string) => boolean;
}

/**
 * The second step of the sign-in (System settings): a code by email, the authenticator app's code, or
 * setting the app up (a QR code and its key) when the person has none yet.
 */
export interface MfaChallenge {
  mfa_required?: boolean;
  method?: 'email' | 'app' | 'enroll';
  email?: string;
  minutes?: number;
  resend_after?: number;
  qr?: string;
  key?: string;
  issuer?: string;
  account?: string;
}

const AuthContext = createContext<AuthValue | null>(null);

/** Forget everything loaded for the previous user, but keep the 'me' query the provider observes. */
function dropCachedData(client: QueryClient) {
  client.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' });
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [sessionEnded, setSessionEnded] = useState(false);
  // The server ends sessions after inactivity; the next API call says so and the app returns to sign-in,
  // dropping every cached record of the previous session.
  useEffect(() => {
    const ended = () => {
      if (!client.getQueryData(['me'])) return;
      dropCachedData(client);
      client.setQueryData(['me'], null);
      setSessionEnded(true);
      toast.info('Sign in again to continue.', 'Your session has ended');
    };
    // The server asks for a new password: read "me" again, and the app shows the password form.
    const pw = () => void client.invalidateQueries({ queryKey: ['me'] });
    window.addEventListener(SESSION_ENDED, ended);
    window.addEventListener(PASSWORD_REQUIRED, pw);
    return () => {
      window.removeEventListener(SESSION_ENDED, ended);
      window.removeEventListener(PASSWORD_REQUIRED, pw);
    };
  }, [client]);
  const meQuery = useQuery({
    queryKey: ['me'],
    queryFn: async () => {
      const session = await api<{ authenticated: boolean }>('/api/auth/csrf/');
      if (!session.authenticated) return null;
      try {
        return await api<Me>('/api/auth/me/');
      } catch (e) {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) return null;
        throw e;
      }
    },
    staleTime: Infinity,
    retry: false,
  });

  const signedIn = useCallback(
    (me: Me) => {
      dropCachedData(client);
      client.setQueryData(['me'], me);
      setSessionEnded(false);
      toast('You are signed in.', `Welcome, ${me.full_name || me.username}`);
    },
    [client],
  );
  const login = useCallback(
    async (username: string, password: string) => {
      // The CSRF token (and its cookie) is fetched now, when the person signs in, not when the page opens.
      const res = await api<Me | MfaChallenge>('/api/auth/login/', { method: 'POST', body: { username, password } });
      if ('mfa_required' in res && res.mfa_required) return res;
      signedIn(res as Me);
      return null;
    },
    [signedIn],
  );
  const verifyCode = useCallback(
    async (code: string) => {
      const res = await api<Me | MfaChallenge>('/api/auth/login/verify/', { method: 'POST', body: { code } });
      if ('mfa_required' in res && res.mfa_required) return res;
      signedIn(res as Me);
      return null;
    },
    [signedIn],
  );
  const resendCode = useCallback(() => api<MfaChallenge>('/api/auth/login/resend/', { method: 'POST' }), []);

  const logout = useCallback(async () => {
    try {
      await api('/api/auth/logout/', { method: 'POST' });
    } catch (e) {
      if (!(e instanceof ApiError && (e.status === 401 || e.status === 403))) {
        toast.error(reasonOf(e), 'You are still signed in');
        return false;
      }
    }
    dropCachedData(client);
    client.setQueryData(['me'], null);
    toast('See you soon.', 'You are signed out');
    return true;
  }, [client]);

  // 1.53: the messages after an action stay on screen as long as System settings says.
  useEffect(() => setMessageSeconds(meQuery.data?.message_seconds), [meQuery.data?.message_seconds]);

  const value = useMemo<AuthValue>(() => {
    const me = meQuery.data ?? null;
    return {
      me,
      loading: meQuery.isLoading,
      login,
      verifyCode,
      resendCode,
      logout,
      sessionEnded,
      canEditGroup: (code, status) => {
        if (!me) return false;
        if (me.permissions.admin) return true;
        // The Focal Point (or the leader) edits only while preparing the task: Draft or Needs completion.
        if (status && status !== 'draft' && status !== 'needs_completion') return false;
        return me.work_groups.some((g) => g.code === code);
      },
    };
  }, [meQuery.data, meQuery.isLoading, login, verifyCode, resendCode, logout, sessionEnded]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}
