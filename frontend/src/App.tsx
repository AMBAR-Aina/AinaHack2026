import { useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import { fetchMe, type Session } from "./api";
import { LiveWidget } from "./LiveWidget";
import { SignIn } from "./SignIn";
import { Studio } from "./Studio";
import { useSession } from "./session";

const Dashboard = lazy(() =>
  import("./Dashboard").then((module) => ({ default: module.Dashboard })),
);

function SignedInApp({
  session,
  onSignOut,
}: {
  session: Session;
  onSignOut: () => void;
}) {
  const [screen, setScreen] = useState<"studio" | "live" | "dashboard">(
    "studio",
  );
  const meQuery = useQuery({
    queryKey: ["me", session.user.id],
    queryFn: () => fetchMe(session.access_token),
  });
  const isAdmin = meQuery.data?.is_admin === true;

  return (
    <>
      <header className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <p className="flex items-center gap-2 text-xl font-black tracking-tight">
            <span aria-hidden="true" className="brand-dot" />
            Àmbar
          </p>
          <span className="text-xs font-semibold text-slate-600">
            Verificació en directe i Studio
          </span>
        </div>
        <nav aria-label="Eines" className="screen-switch w-full sm:w-[28rem]">
          <button
            aria-pressed={screen === "studio"}
            onClick={() => setScreen("studio")}
            type="button"
          >
            Studio
          </button>
          <button
            aria-pressed={screen === "live"}
            onClick={() => setScreen("live")}
            type="button"
          >
            Widget en directe
          </button>
          <button
            aria-pressed={screen === "dashboard"}
            onClick={() => setScreen("dashboard")}
            type="button"
          >
            Tauler
          </button>
        </nav>
        <div className="flex w-full items-center justify-end gap-2 text-xs text-slate-600">
          {isAdmin && <span className="meta-chip">Admin</span>}
          <span>{session.user.email}</span>
          <button className="underline" onClick={onSignOut} type="button">
            Surt
          </button>
        </div>
      </header>
      {screen === "studio" && (
        <Studio accessToken={session.access_token} isAdmin={isAdmin} />
      )}
      {screen === "live" && <LiveWidget accessToken={session.access_token} />}
      {screen === "dashboard" && (
        <Suspense
          fallback={<p className="text-sm text-slate-600">Carregant…</p>}
        >
          <Dashboard accessToken={session.access_token} />
        </Suspense>
      )}
    </>
  );
}

export function App() {
  const { session, isExpired, changeSession } = useSession();
  const queryClient = useQueryClient();

  return (
    <main className="app-shell mx-auto min-h-dvh max-w-[460px] bg-[#faf8f2] px-5 pt-6 pb-10 sm:px-7 lg:max-w-5xl">
      {session === null && <SignIn onSignedIn={changeSession} />}
      {session !== null && isExpired && (
        <p className="text-sm text-slate-600">Reconnectant…</p>
      )}
      {session !== null && !isExpired && (
        <SignedInApp
          onSignOut={() => {
            queryClient.clear();
            changeSession(null);
          }}
          session={session}
        />
      )}
    </main>
  );
}
