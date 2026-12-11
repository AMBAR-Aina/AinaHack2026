import { useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import wordmarkUrl from "../../Brand/logo/wordmark/svg/falc-wordmark-on-light.svg";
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
      <header className="sticky top-0 z-20 border-b border-line bg-paper/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-8">
          <a className="inline-block" href="/">
            <img alt="Falç" className="h-10 w-auto" src={wordmarkUrl} />
          </a>
          <nav
            aria-label="Eines"
            className="segmented order-last w-full md:order-none md:w-auto"
          >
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
          <div className="flex items-center gap-3 text-sm text-grey">
            {isAdmin && (
              <span className="label rounded-chip bg-salvia px-2.5 py-[5px] text-ampolla">
                Admin
              </span>
            )}
            <span className="hidden sm:inline">{session.user.email}</span>
            <button
              className="font-medium text-ink underline underline-offset-4"
              onClick={onSignOut}
              type="button"
            >
              Surt
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 pt-10 pb-20 sm:px-8 sm:pt-14">
        {screen === "studio" && (
          <Studio accessToken={session.access_token} isAdmin={isAdmin} />
        )}
        {screen === "live" && <LiveWidget accessToken={session.access_token} />}
        {screen === "dashboard" && (
          <Suspense fallback={<p className="text-sm text-grey">Carregant…</p>}>
            <Dashboard accessToken={session.access_token} />
          </Suspense>
        )}
      </main>
    </>
  );
}

export function App() {
  const { session, isExpired, changeSession } = useSession();
  const queryClient = useQueryClient();

  return (
    <div className="min-h-dvh">
      {session === null && <SignIn onSignedIn={changeSession} />}
      {session !== null && isExpired && (
        <p className="p-8 text-sm text-grey">Reconnectant…</p>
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
    </div>
  );
}
