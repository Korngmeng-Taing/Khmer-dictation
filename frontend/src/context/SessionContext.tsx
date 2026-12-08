import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { ApiError, apiClient } from "../api/client";
import type { SessionInfo } from "../types/api";

export const SESSION_STORAGE_KEY = "khmerdictation_session_id";

interface SessionContextValue {
  session: SessionInfo | null;
  sessionId: string | null;
  loading: boolean;
  error: string | null;
  ensureSession: () => Promise<SessionInfo>;
  refreshSession: () => Promise<void>;
}

const SessionContext = createContext<SessionContextValue | undefined>(
  undefined
);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const ensureSession = useCallback(async (): Promise<SessionInfo> => {
    setLoading(true);
    setError(null);
    try {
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
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Unable to initialize anonymous learning session.";
      setError(message);
      throw err;
    } finally {
      setLoading(false);
    }
  }, []);

  const refreshSession = useCallback(async () => {
    const storedId = localStorage.getItem(SESSION_STORAGE_KEY);
    if (!storedId) return;
    try {
      await ensureSession();
    } catch {
      // handled in state
    }
  }, [ensureSession]);

  useEffect(() => {
    const storedId = localStorage.getItem(SESSION_STORAGE_KEY);
    if (storedId && !session) {
      void ensureSession().catch(() => {
        // surfaced via context error state
      });
    }
  }, [ensureSession, session]);

  return (
    <SessionContext.Provider
      value={{
        session,
        sessionId: session?.session_id ?? localStorage.getItem(SESSION_STORAGE_KEY),
        loading,
        error,
        ensureSession,
        refreshSession,
      }}
    >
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
