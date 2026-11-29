import { createContext, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { apiBaseUrl, createClient } from '../api/client';
import { createGateway, type Gateway } from '../api/gateway';
import type { Session, User } from '../api/types';

const STORAGE_KEY = 'scd.session';

interface AppContextValue {
  gateway: Gateway;
  user: User | null;
  signIn: (session: Session) => void;
  signOut: () => void;
}

const AppContext = createContext<AppContextValue | null>(null);

function storedSession(): Session | null {
  try {
    return JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? 'null') as Session | null;
  } catch {
    return null;
  }
}

/** Holds the session (memory and sessionStorage) and the gateway that uses it. */
export function AuthProvider({ children, gateway }: { children: ReactNode; gateway?: Gateway }) {
  const [session, setSession] = useState<Session | null>(storedSession);
  const token = useRef<string | null>(session?.token ?? null);

  const value = useMemo(() => {
    const signIn = (next: Session) => {
      token.current = next.token;
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      setSession(next);
    };
    const signOut = () => {
      token.current = null;
      sessionStorage.removeItem(STORAGE_KEY);
      setSession(null);
    };
    const api =
      gateway ??
      createGateway(
        createClient({
          baseUrl: apiBaseUrl(),
          getToken: () => token.current,
          onUnauthorized: signOut,
        }),
      );
    return { gateway: api, signIn, signOut };
  }, [gateway]);

  const full = useMemo(() => ({ ...value, user: session?.user ?? null }), [value, session]);
  return <AppContext.Provider value={full}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
  const value = useContext(AppContext);
  if (!value) throw new Error('useApp needs an AuthProvider');
  return value;
}

export const useGateway = () => useApp().gateway;
