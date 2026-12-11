import { ChevronRight } from "lucide-react";
import { useState } from "react";
import halftoneWaveUrl from "../../Brand/graphics/svg/falc-halftone-wave-hero.svg";
import { FalcPill, VerdictChip, verdictTitle } from "./Verdict";

const clips = {
  science: {
    position: 1,
    next: "geography",
    topic: "Ciència",
    claim: "La Terra gira al voltant del Sol.",
    verdict: "green",
    reason:
      "La Terra completa una òrbita al voltant del Sol en aproximadament 365 dies.",
  },
  geography: {
    position: 2,
    next: "current",
    topic: "Geografia",
    claim: "Barcelona és la capital d'Itàlia.",
    verdict: "red",
    reason:
      "La capital d'Itàlia és Roma. Barcelona és la capital de Catalunya.",
  },
  current: {
    position: 3,
    next: "science",
    topic: "Actualitat",
    claim: "Aquest estiu ha estat el més calorós de la història.",
    verdict: "amber",
    reason:
      "Falten el lloc, l'any i les dades de referència per fer la comparació.",
  },
} as const;

export function BubbleDemo() {
  const [clipId, setClipId] = useState<keyof typeof clips>("science");
  const [isOpen, setIsOpen] = useState(false);
  const clip = clips[clipId];

  return (
    <section
      aria-labelledby="bubble-heading"
      className="grid items-center gap-10 lg:grid-cols-[minmax(0,1fr)_380px]"
    >
      <div className="max-w-lg">
        <p className="eyebrow">Demostració</p>
        <h2
          className="mt-3 font-display text-[22px]/[26px] font-bold tracking-[-0.5px]"
          id="bubble-heading"
        >
          Un semàfor al teu feed.
        </h2>
        <p className="mt-3 text-[16px]/[24px] text-grey">
          Toca l'etiqueta falç per veure l'afirmació i el motiu del veredicte.
          Els vídeos d'aquesta demostració són simulats.
        </p>
        <button
          className="button-secondary mt-6"
          onClick={() => {
            setClipId(clip.next);
            setIsOpen(false);
          }}
          type="button"
        >
          Vídeo següent
          <ChevronRight aria-hidden="true" className="size-4" />
        </button>
      </div>

      <article className="relative mx-auto flex aspect-[9/16] w-full max-w-[360px] flex-col overflow-hidden rounded-[28px] bg-ampolla-3 p-4 text-white shadow-card">
        <img
          alt=""
          className="pointer-events-none absolute inset-x-0 bottom-0 w-full scale-[2.2] origin-bottom"
          src={halftoneWaveUrl}
        />
        <div className="relative flex items-center justify-between gap-2">
          <button
            aria-controls="bubble-explanation"
            aria-expanded={isOpen}
            aria-label={`Veredicte de falç: ${verdictTitle[clip.verdict]}`}
            className="rounded-full"
            onClick={() => setIsOpen(!isOpen)}
            type="button"
          >
            <FalcPill isOpen={isOpen} state={clip.verdict} />
          </button>
          <span className="text-xs text-white/70">
            Feed simulat · {clip.position}/{Object.keys(clips).length}
          </span>
        </div>

        <div className="relative mt-auto space-y-3">
          <p className="label text-white/70">{clip.topic}</p>
          <p
            className={`claim-caption text-[19px]/[25px] transition-opacity ${
              isOpen && clip.verdict === "red"
                ? "line-through decoration-fals decoration-[3px] opacity-60"
                : ""
            }`}
          >
            {clip.claim}
          </p>
          <div
            className="space-y-2 rounded-[20px] bg-paper p-4 text-ink shadow-float"
            hidden={!isOpen}
            id="bubble-explanation"
          >
            <VerdictChip verdict={clip.verdict} />
            <p className="font-display text-xl/6 font-bold tracking-[-0.4px]">
              {verdictTitle[clip.verdict]}
            </p>
            <p className="text-sm/5 text-grey">{clip.reason}</p>
          </div>
        </div>
      </article>
    </section>
  );
}
