import { useEffect, useState } from "react";
import { refreshSession, type Session, sessionSchema } from "./api";

const STORAGE_KEY = "ambar-session";
const REFRESH_MARGIN_MS = 60_000;

function readStoredSession(): Session | null {
  const stored = sessionSchema.safeParse(
    JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null"),
  );
  return stored.success ? stored.data : null;
}

function writeStoredSession(session: Session | null) {
  if (session) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } else {
    localStorage.removeItem(STORAGE_KEY);
  }
}

function millisecondsUntilRefresh(session: Session): number {
  return Date.parse(session.expires_at) - Date.now() - REFRESH_MARGIN_MS;
}

export function useSession() {
  const [session, setSession] = useState<Session | null>(readStoredSession);

  useEffect(() => {
    let timer: number | undefined;
    if (session) {
      timer = window.setTimeout(
        () => {
          refreshSession(session.refresh_token).then(
            (renewed) => {
              writeStoredSession(renewed);
              setSession(renewed);
            },
            () => {
              writeStoredSession(null);
              setSession(null);
            },
          );
        },
        Math.max(0, millisecondsUntilRefresh(session)),
      );
    }
    return () => window.clearTimeout(timer);
  }, [session]);

  function changeSession(next: Session | null) {
    writeStoredSession(next);
    setSession(next);
  }

  return {
    session,
    isExpired: session !== null && millisecondsUntilRefresh(session) <= 0,
    changeSession,
  };
}
