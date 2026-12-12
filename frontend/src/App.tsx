import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BarChart3, Gauge, Radio, ScanSearch } from "lucide-react";
import { lazy, type MouseEvent, Suspense, useEffect, useState } from "react";
import dotWaveformUrl from "../../Brand/graphics/svg/falc-dot-waveform.svg";
import wordmarkUrl from "../../Brand/logo/wordmark/svg/falc-wordmark-on-light.svg";
import { fetchMe, type Session } from "./api";
import { LiveWidget } from "./LiveWidget";
import { SignIn } from "./SignIn";
import { Studio } from "./Studio";
import { useSession } from "./session";

const screenOrder = ["studio", "live", "dashboard", "admin"] as const;
type Screen = (typeof screenOrder)[number];

const Dashboard = lazy(() =>
  import("./Dashboard").then((module) => ({ default: module.Dashboard })),
);

const screenConfig = {
  studio: {
    href: "/studio",
    label: "Studio",
    title: "Studio · Falç",
    Icon: ScanSearch,
  },
  live: {
    href: "/studio?tab=live",
    label: "En directe",
    title: "En directe · Falç",
    Icon: Radio,
  },
  dashboard: {
    href: "/studio?tab=demo",
    label: "Demo",
    title: "Demo · Falç",
    Icon: BarChart3,
  },
  admin: {
    href: "/tauler",
    label: "Tauler",
    title: "Tauler · Falç",
    Icon: Gauge,
  },
} as const;

function readScreenFromLocation(): Screen {
  if (window.location.pathname.startsWith("/tauler")) {
    return "admin";
  }
  const tab = new URLSearchParams(window.location.search).get("tab");
  if (tab === "live") {
    return "live";
  }
  if (tab === "demo" || tab === "dashboard") {
    return "dashboard";
  }
  return "studio";
}

function isPlainNavigationClick(event: MouseEvent<HTMLAnchorElement>): boolean {
  return (
    event.button === 0 &&
    !event.metaKey &&
    !event.ctrlKey &&
    !event.shiftKey &&
    !event.altKey
  );
}

type SignedInHeaderProps = {
  screen: Screen;
  onSelectScreen: (next: Screen) => void;
  email: string;
  isAdmin: boolean;
  onSignOut: () => void;
};

function AppHeader({ signedIn }: { signedIn?: SignedInHeaderProps }) {
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-paper/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-8">
        <a
          aria-label="Falç — Inici"
          className="inline-flex items-center"
          href="/"
        >
          <img alt="Falç" className="h-10 w-auto" src={wordmarkUrl} />
        </a>
        {signedIn !== undefined && signedIn.screen !== "admin" && (
          <nav
            aria-label="Eines"
            className="segmented order-last w-full md:order-none md:w-auto"
          >
            {screenOrder
              .filter((id) => id !== "admin" || signedIn.isAdmin)
              .map((id) => {
                const { href, label, Icon } = screenConfig[id];
                return (
                  <a
                    aria-current={signedIn.screen === id ? "page" : undefined}
                    href={href}
                    key={id}
                    onClick={(event) => {
                      if (isPlainNavigationClick(event)) {
                        event.preventDefault();
                        signedIn.onSelectScreen(id);
                      }
                    }}
                  >
                    <Icon aria-hidden="true" className="size-4 shrink-0" />
                    {label}
                  </a>
                );
              })}
          </nav>
        )}
        <div className="flex items-center gap-3 text-sm text-grey">
          <a
            className="inline-flex items-center gap-1.5 font-medium text-grey transition-colors hover:text-ink"
            href="/"
          >
            {signedIn === undefined && (
              <ArrowLeft aria-hidden="true" className="size-4" />
            )}
            Inici
          </a>
          {signedIn !== undefined && (
            <>
              {signedIn.isAdmin && (
                <span className="label rounded-chip bg-salvia px-2.5 py-[5px] text-ampolla">
                  Admin
                </span>
              )}
              <span className="hidden lg:inline">{signedIn.email}</span>
              <button
                className="font-medium text-ink underline underline-offset-4"
                onClick={signedIn.onSignOut}
                type="button"
              >
                Surt
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}

function SignedInApp({
  session,
  onSignOut,
}: {
  session: Session;
  onSignOut: () => void;
}) {
  const [screen, setScreen] = useState<Screen>(readScreenFromLocation);
  const meQuery = useQuery({
    queryKey: ["me", session.user.id],
    queryFn: () => fetchMe(session.access_token),
  });
  const isAdmin = meQuery.data?.is_admin === true;

  useEffect(() => {
    document.title = screenConfig[screen].title;
  }, [screen]);

  useEffect(() => {
    const syncScreen = () => setScreen(readScreenFromLocation());
    window.addEventListener("popstate", syncScreen);
    return () => window.removeEventListener("popstate", syncScreen);
  }, []);

  function navigate(next: Screen) {
    if (next !== screen) {
      window.history.pushState(null, "", screenConfig[next].href);
      setScreen(next);
    }
  }

  return (
    <>
      <AppHeader
        signedIn={{
          email: session.user.email,
          isAdmin,
          onSelectScreen: navigate,
          onSignOut,
          screen,
        }}
      />
      <main
        className={`mx-auto px-4 pt-10 pb-20 sm:px-8 sm:pt-14 ${screen === "admin" || screen === "dashboard" ? "max-w-[1440px]" : "max-w-6xl"}`}
      >
        {screen === "studio" && (
          <Studio accessToken={session.access_token} isAdmin={isAdmin} />
        )}
        {screen === "live" && <LiveWidget accessToken={session.access_token} />}
        {screen === "dashboard" && (
          <Suspense fallback={<p className="text-sm text-grey">Carregant…</p>}>
            <Dashboard accessToken={session.access_token} dataset="synthetic" />
          </Suspense>
        )}
        {screen === "admin" && (
          <>
            <iframe
              allow="encrypted-media; picture-in-picture; fullscreen"
              className="card mb-8 aspect-video w-full overflow-hidden"
              src="https://www.youtube-nocookie.com/embed/-Sb3vQkUm6E"
              title="Demo de Falç"
            />
            <Suspense
              fallback={<p className="text-sm text-grey">Carregant…</p>}
            >
              <Dashboard accessToken={session.access_token} dataset="real" />
            </Suspense>
          </>
        )}
      </main>
    </>
  );
}

export function App() {
  const { session, isExpired, changeSession } = useSession();
  const queryClient = useQueryClient();

  useEffect(() => {
    if (session === null) {
      document.title = "Entra · Falç";
    }
  }, [session]);

  return (
    <div className="min-h-dvh">
      {session === null && (
        <>
          <AppHeader />
          <SignIn onSignedIn={changeSession} />
        </>
      )}
      {session !== null && isExpired && (
        <>
          <AppHeader />
          <main className="mx-auto max-w-6xl px-4 pt-10 pb-20 sm:px-8 sm:pt-14">
            <div className="card-large flex items-center gap-4 p-5 sm:max-w-md">
              <img
                alt=""
                className="pixel-pulse h-10 w-auto [animation-duration:1.2s]"
                src={dotWaveformUrl}
              />
              <p className="text-sm text-grey">Reconnectant la sessió…</p>
            </div>
          </main>
        </>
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
