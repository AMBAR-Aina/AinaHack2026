import { useState } from "react";
import { LiveWidget } from "./LiveWidget";
import { Studio } from "./Studio";

export function App() {
  const [screen, setScreen] = useState<"studio" | "live">("studio");
  return (
    <main className="app-shell mx-auto min-h-dvh max-w-[460px] bg-[#faf8f2] px-5 pt-6 pb-10 sm:px-7 lg:max-w-5xl">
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
        <nav aria-label="Eines" className="screen-switch w-full sm:w-80">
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
        </nav>
      </header>
      {screen === "studio" ? <Studio /> : <LiveWidget />}
    </main>
  );
}
