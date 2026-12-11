import { useState } from "react";
import { BubbleDemo } from "./BubbleDemo";
import { Studio } from "./Studio";

export function App() {
  const [screen, setScreen] = useState<"studio" | "bubble">("studio");
  return (
    <main className="app-shell mx-auto min-h-dvh max-w-[440px] bg-[#faf8f2] px-5 pt-6 pb-8 sm:px-7">
      <header className="mb-6 flex items-center justify-between gap-3">
        <p className="flex items-center gap-2 text-xl font-black tracking-tight">
          <span aria-hidden="true" className="brand-dot" />
          Àmbar
        </p>
        <span className="text-xs font-semibold text-slate-600">
          Verificació en català
        </span>
      </header>
      <nav aria-label="Eines" className="screen-switch mb-7">
        <button
          aria-pressed={screen === "studio"}
          onClick={() => setScreen("studio")}
          type="button"
        >
          Studio
        </button>
        <button
          aria-pressed={screen === "bubble"}
          onClick={() => setScreen("bubble")}
          type="button"
        >
          Bombolla
        </button>
      </nav>
      {screen === "studio" ? <Studio /> : <BubbleDemo />}
    </main>
  );
}
