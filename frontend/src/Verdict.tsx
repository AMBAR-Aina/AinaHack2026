import trueLightUrl from "../../Brand/graphics/pixel-light/falc-light-cert.svg";
import misleadingLightUrl from "../../Brand/graphics/pixel-light/falc-light-enganyos.svg";
import listeningLightUrl from "../../Brand/graphics/pixel-light/falc-light-escoltant.svg";
import falseLightUrl from "../../Brand/graphics/pixel-light/falc-light-fals.svg";
import trueSemaphoreUrl from "../../Brand/graphics/semaphore/falc-semaphore-cert.svg";
import misleadingSemaphoreUrl from "../../Brand/graphics/semaphore/falc-semaphore-enganyos.svg";
import listeningSemaphoreUrl from "../../Brand/graphics/semaphore/falc-semaphore-escoltant.svg";
import falseSemaphoreUrl from "../../Brand/graphics/semaphore/falc-semaphore-fals.svg";
import symbolOnDarkUrl from "../../Brand/logo/symbol/svg/falc-symbol-on-dark-nodot.svg";
import type { FactCheck } from "./api";

export type Verdict = FactCheck["claims"][number]["verdict"];
export type LightState = Verdict | "listening";

export const verdictLabel: Record<Verdict | "checking", string> = {
  red: "Fals",
  amber: "Enganyós",
  green: "Cert",
  checking: "Verificant…",
};

export const verdictTitle: Record<Verdict, string> = {
  red: "No t'ho creguis · Fals",
  amber: "Compte · Enganyós",
  green: "Pots creure-t'ho · Cert",
};

export const verdictVideoColor: Record<Verdict, string> = {
  red: "#E5484D",
  amber: "#F0A23B",
  green: "#35B37E",
};

export const pixelLightUrl: Record<LightState, string> = {
  red: falseLightUrl,
  amber: misleadingLightUrl,
  green: trueLightUrl,
  listening: listeningLightUrl,
};

export const semaphoreUrl: Record<LightState, string> = {
  red: falseSemaphoreUrl,
  amber: misleadingSemaphoreUrl,
  green: trueSemaphoreUrl,
  listening: listeningSemaphoreUrl,
};

export function VerdictChip({ verdict }: { verdict: Verdict | "checking" }) {
  return (
    <span
      className="label inline-flex items-center gap-1.5 rounded-chip bg-(--verdict)/12 px-2.5 py-[5px] whitespace-nowrap text-[color-mix(in_oklab,var(--verdict)_75%,var(--color-ink))]"
      data-verdict={verdict}
    >
      <span
        aria-hidden="true"
        className="size-[7px] rounded-full bg-(--verdict)"
      />
      {verdictLabel[verdict]}
    </span>
  );
}

function TrafficLight({ verdict }: { verdict: Verdict }) {
  return (
    <span
      aria-hidden="true"
      className="flex shrink-0 flex-col gap-1 rounded-full bg-black px-1 py-[5px]"
    >
      {(["red", "amber", "green"] as const).map((light) => (
        <span
          className="size-[9px] rounded-full bg-[#3A3A3A] data-[lit=true]:bg-(--verdict-video)"
          data-lit={light === verdict}
          key={light}
        />
      ))}
    </span>
  );
}

export function VerdictBanner({
  verdict,
  text,
}: {
  verdict: Verdict;
  text: string;
}) {
  return (
    <div
      className="flex items-center gap-3 rounded-card bg-glass px-3.5 py-3 shadow-float outline-2 -outline-offset-1 outline-(--verdict-video)"
      data-verdict={verdict}
    >
      <TrafficLight verdict={verdict} />
      <div className="min-w-0 space-y-0.5">
        <p className="text-sm font-bold text-(--verdict-video)">
          {verdictTitle[verdict]}
        </p>
        <p className="text-[12.5px] leading-snug text-white/85">{text}</p>
      </div>
    </div>
  );
}

export function FalcPill({
  state,
  isOpen,
}: {
  state: LightState;
  isOpen: boolean;
}) {
  return (
    <span className="inline-flex items-center gap-2 rounded-full bg-(--falc-overlay-pill) py-1.5 pr-3 pl-2.5 text-white backdrop-blur">
      <img alt="" className="h-[17px] w-auto" src={symbolOnDarkUrl} />
      <span className="font-display text-[13px] font-bold">falç</span>
      {isOpen ? (
        <>
          <img alt="" className="h-3" src={semaphoreUrl[state]} />
          {state !== "listening" && (
            <span className="label">{verdictLabel[state]}</span>
          )}
        </>
      ) : (
        <img
          alt=""
          className={`size-3 ${state === "listening" ? "pixel-pulse" : ""}`}
          src={pixelLightUrl[state]}
        />
      )}
    </span>
  );
}
