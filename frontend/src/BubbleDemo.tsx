import { useState } from "react";
import { VerdictTag } from "./VerdictTag";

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
    <section aria-labelledby="bubble-heading">
      <p className="eyebrow">Demostració</p>
      <h1 id="bubble-heading" className="screen-title">
        Un semàfor al teu feed.
      </h1>
      <p className="mt-2 mb-5 text-sm leading-relaxed text-slate-700">
        Toca la bombolla per veure l'afirmació i el motiu del veredicte. Els
        vídeos d'aquesta demostració són simulats.
      </p>
      <article className="mock-feed" data-verdict={clip.verdict}>
        <span className="feed-label">
          Feed simulat · {clip.position}/{Object.keys(clips).length}
        </span>
        <div aria-hidden="true" className="feed-art" />
        <div className="relative space-y-2">
          <p className="text-xs font-bold tracking-wider uppercase">
            {clip.topic}
          </p>
          <p className="text-[1.65rem] leading-tight font-black tracking-tight">
            {clip.claim}
          </p>
          <button
            aria-controls="bubble-explanation"
            aria-expanded={isOpen}
            className="bubble-button"
            onClick={() => setIsOpen(!isOpen)}
            type="button"
          >
            <VerdictTag verdict={clip.verdict} />
          </button>
          <div
            className="bubble-explanation"
            hidden={!isOpen}
            id="bubble-explanation"
          >
            <p className="mb-1 font-bold">{clip.claim}</p>
            <p>{clip.reason}</p>
          </div>
        </div>
      </article>
      <button
        className="secondary-button mt-3 w-full"
        onClick={() => {
          setClipId(clip.next);
          setIsOpen(false);
        }}
        type="button"
      >
        Vídeo següent
      </button>
    </section>
  );
}
