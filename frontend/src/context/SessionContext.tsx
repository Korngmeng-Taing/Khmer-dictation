import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ApiError, apiClient } from "../api/client";
import type { SessionInfo } from "../types/api";

export const SESSION_STORAGE_KEY = "khmerdictation_session_id";

interface SessionContextValue {
  session: SessionInfo | null;
  ensureSession: () => Promise<SessionInfo>;
}

const SessionContext = createContext<SessionContextValue | undefined>(
  undefined
);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<SessionInfo | null>(null);
  // Shared in-flight promise so concurrent callers (e.g. React StrictMode
  // double-invoked effects) create exactly one anonymous session.
  const inFlightRef = useRef<Promise<SessionInfo> | null>(null);

  const ensureSession = useCallback((): Promise<SessionInfo> => {
    if (inFlightRef.current) {
      return inFlightRef.current;
    }

    const run = (async (): Promise<SessionInfo> => {
      const storedId = localStorage.getItem(SESSION_STORAGE_KEY);
      if (storedId) {
        try {
          const existing = await apiClient.getSession(storedId);
          setSession(existing);
          return existing;
        } catch (err) {
          if (err instanceof ApiError && (err.status === 404 || err.status === 400)) {
            localStorage.removeItem(SESSION_STORAGE_KEY);
          } else {
            throw err;
          }
        }
      }

      const created = await apiClient.createSession();
      localStorage.setItem(SESSION_STORAGE_KEY, created.session_id);
      setSession(created);
      return created;
    })();

    inFlightRef.current = run;
    run.finally(() => {
      if (inFlightRef.current === run) {
        inFlightRef.current = null;
      }
    }).catch(() => {
      // Rejection is surfaced to the caller; avoid an unhandled rejection here.
    });
    return run;
  }, []);

  useEffect(() => {
    const storedId = localStorage.getItem(SESSION_STORAGE_KEY);
    if (storedId && !session) {
      void ensureSession().catch(() => {
        // surfaced via the caller's error handling
      });
    }
  }, [ensureSession, session]);

  return (
    <SessionContext.Provider value={{ session, ensureSession }}>
      {children}
    </SessionContext.Provider>
  );
}

export function useAnonymousSession(): SessionContextValue {
  const ctx = useContext(SessionContext);
  if (!ctx) {
    throw new Error("useAnonymousSession must be used within SessionProvider");
  }
  return ctx;
}
