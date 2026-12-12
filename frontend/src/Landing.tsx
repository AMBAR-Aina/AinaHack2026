import {
  ArrowRight,
  CircleCheck,
  CircleX,
  Database,
  Download,
  Minus,
  Play,
  Plus,
  Quote,
  Search,
} from "lucide-react";
import { useEffect, useState } from "react";
import dotWaveformOnDark from "../../Brand/graphics/svg/falc-dot-waveform-on-dark.svg";
import halftoneCorner from "../../Brand/graphics/svg/falc-halftone-corner.svg";
import halftoneWaveCta from "../../Brand/graphics/svg/falc-halftone-wave-cta.svg";
import halftoneWaveHero from "../../Brand/graphics/svg/falc-halftone-wave-hero.svg";
import questionMarkBold from "../../Brand/logo/question-mark/falc-question-mark-bold.svg";
import symbolOnLight from "../../Brand/logo/symbol/svg/falc-symbol-on-light.svg";
import wordmarkOnDark from "../../Brand/logo/wordmark/svg/falc-wordmark-on-dark.svg";
import wordmarkOnLight from "../../Brand/logo/wordmark/svg/falc-wordmark-on-light.svg";
import { CutFilm } from "./CutFilm";
import {
  AndroidLogo,
  ButtonLink,
  type ButtonTone,
  ClaimCard,
  delayStyle,
  pageGutter,
  ReelTag,
  SectionHeader,
  SourceRow,
  useRevealOnScroll,
  VerdictChip,
} from "./LandingParts";
import { copy, type FooterLink } from "./landingCopy";
import { TesterInvite } from "./TesterInvite";

const androidUrl =
  "https://github.com/AMBAR-Aina/AinaHack2026/releases/download/android/Fals.apk";
const navTargets = ["#com-funciona", "#base-de-fets"];
const heroCardPositions = [
  { left: "6.3%", bottom: "170px" },
  { left: "50%", bottom: "80px", translate: "-50% 0" },
  { right: "6.3%", bottom: "175px" },
];
const footerLinkTargets: Record<FooterLink, string> = {
  App: "#descarrega",
  "Base de fets": "#base-de-fets",
  "Com verifiquem": "#com-funciona",
};

const contrastStepSources = [
  {
    icon: Database,
    source: {
      title: "Base de fets Falç",
      meta: "Verificat · 3CatInfo · VilaWeb",
    },
  },
  {
    icon: Search,
    source: { title: "Cercador de fets", meta: "3 articles verificats" },
  },
];

function Nav() {
  return (
    <header className={`${pageGutter} flex items-center gap-8 py-[22px]`}>
      <a href="/">
        <img alt="Falç" className="h-10 w-auto" src={wordmarkOnLight} />
      </a>
      <nav aria-label="Principal" className="ml-auto hidden md:block">
        <ul className="flex items-center gap-8 text-[14px]">
          {copy.nav.links.map((label, index) => (
            <li key={label}>
              <a className="hover:text-ampolla-2" href={navTargets[index]}>
                {label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <div className="ml-auto flex items-center gap-2.5 md:ml-0">
        <ButtonLink href="#descarrega" icon={Download} tone="primary">
          {copy.nav.cta}
        </ButtonLink>
      </div>
    </header>
  );
}

function DownloadButtons({ tone }: { tone: ButtonTone }) {
  const [iphone, android] = copy.stores;
  return (
    <>
      <TesterInvite label={iphone} tone={tone} />
      <ButtonLink href={androidUrl} icon={AndroidLogo} tone={tone}>
        {android}
      </ButtonLink>
    </>
  );
}

function Hero() {
  const { hero } = copy;
  return (
    <section aria-labelledby="hero-title" className="relative overflow-hidden">
      <img
        alt=""
        className="pointer-events-none absolute inset-x-0 bottom-0 w-full lg:h-[320px] lg:object-cover lg:object-bottom"
        src={halftoneWaveHero}
      />
      <div
        className={`${pageGutter} relative flex flex-col items-center pt-16 pb-56 text-center md:pt-24 lg:h-[clamp(700px,calc(100dvh-100px),880px)] lg:justify-center lg:pt-0 lg:pb-[280px]`}
      >
        <h1
          className="relative flex items-end gap-2 pt-9 pb-7 md:gap-4"
          id="hero-title"
        >
          <span className="font-display text-[clamp(52px,7.8vw,112px)] leading-[0.82] font-bold tracking-[-0.045em] whitespace-nowrap">
            {hero.headline}
          </span>
          <img
            alt="?"
            className="mb-[0.5%] h-[clamp(38px,5.75vw,82px)] w-auto"
            src={questionMarkBold}
          />
        </h1>
        <p className="relative max-w-[900px] font-display text-[19px] leading-[1.2] font-bold tracking-[-0.5px] md:text-[22px] md:tracking-[-0.5px]">
          {hero.slogan}
        </p>
        <p className="relative mt-4 max-w-[520px] text-[15px] leading-[23px] text-grey">
          {hero.sub}
        </p>
        <div className="relative mt-6 flex flex-wrap justify-center gap-3">
          <DownloadButtons tone="primary" />
          <ButtonLink href="#com-funciona" icon={Play} tone="secondary">
            {hero.secondaryCta}
          </ButtonLink>
        </div>
        <ul className="relative mt-16 flex flex-col items-center gap-8 lg:static lg:mt-0">
          {hero.claimCards.map((card, index) => (
            <li
              className="lg:absolute"
              key={card.flagged}
              style={{
                ...heroCardPositions[index],
                transform: `rotate(${card.rotationDeg}deg)`,
                transformOrigin: "top left",
              }}
            >
              <div className="hero-card" style={delayStyle(250 + index * 180)}>
                <ClaimCard
                  after={card.after}
                  before={card.before}
                  flagged={card.flagged}
                  label={copy.reel.labels[card.verdict]}
                  name={copy.reel.name}
                  verdict={card.verdict}
                />
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

const countUpDurationMs = 1400;
const statStaggerMs = 150;

function parseStatValue(value: string): {
  target: number;
  decimals: number;
  suffix: string;
} {
  const match = /^(\d+)(?:,(\d+))?(.*)$/.exec(value);
  if (match === null) {
    throw new Error(`copy.json stat "${value}" does not start with a number`);
  }
  const [, whole = "", fraction = "", suffix = ""] = match;
  return {
    target: Number(`${whole}.${fraction || "0"}`),
    decimals: fraction.length,
    suffix,
  };
}

function useCountUp(target: number, isRunning: boolean, delayMs: number) {
  const [current, setCurrent] = useState(0);
  useEffect(() => {
    if (isRunning) {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        setCurrent(target);
        return undefined;
      }
      let frame = 0;
      const startedAt = performance.now() + delayMs;
      const tick = (now: number) => {
        const progress = Math.min(
          1,
          Math.max(0, (now - startedAt) / countUpDurationMs),
        );
        setCurrent(target * (1 - (1 - progress) ** 3));
        if (progress < 1) {
          frame = requestAnimationFrame(tick);
        }
      };
      frame = requestAnimationFrame(tick);
      return () => cancelAnimationFrame(frame);
    }
    return undefined;
  }, [target, isRunning, delayMs]);
  return current;
}

function CountUpValue({
  value,
  isRunning,
  delayMs,
}: {
  value: string;
  isRunning: boolean;
  delayMs: number;
}) {
  const { target, decimals, suffix } = parseStatValue(value);
  const current = useCountUp(target, isRunning, delayMs);
  return (
    <>
      <span aria-hidden="true" className="tabular-nums">
        {current.toFixed(decimals).replace(".", ",")}
        {suffix}
      </span>
      <span className="sr-only">{value}</span>
    </>
  );
}

function Stats() {
  const { ref, isShown } = useRevealOnScroll<HTMLDListElement>();
  return (
    <section aria-label="Xifres" className="bg-ampolla">
      <dl
        className={`${pageGutter} grid grid-cols-2 gap-y-8 py-12 md:grid-cols-4 md:divide-x md:divide-white/15`}
        data-shown={isShown}
        ref={ref}
      >
        {copy.stats.map((stat, index) => (
          <div
            className="reveal-item flex flex-col gap-1 px-2 md:px-8"
            key={stat.value}
            style={delayStyle(index * statStaggerMs)}
          >
            <dt className="order-2 text-[14px] text-white/70">{stat.label}</dt>
            <dd
              className={`order-1 font-display text-[26px] font-bold tracking-[-0.8px] md:text-[32px] ${stat.accent ? "text-fusta-light" : "text-white"}`}
            >
              <CountUpValue
                delayMs={index * statStaggerMs}
                isRunning={isShown}
                value={stat.value}
              />
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function StepVisual({ step }: { step: number }) {
  if (step === 0) {
    return (
      <div className="flex h-[220px] items-center justify-center rounded-card bg-ampolla">
        <img
          alt=""
          className="step-wave w-[380px] max-w-[85%]"
          loading="lazy"
          src={dotWaveformOnDark}
        />
      </div>
    );
  }
  if (step === 1) {
    return (
      <ul className="step-sources flex h-[220px] flex-col justify-center gap-2.5 rounded-card bg-paper p-5">
        {contrastStepSources.map((row) => (
          <SourceRow
            icon={row.icon}
            key={row.source.title}
            source={row.source}
            surface="white"
          />
        ))}
      </ul>
    );
  }
  return (
    <div className="flex h-[220px] items-center justify-center rounded-card bg-[#2E3A35] p-5">
      <div className="step-banner">
        <ReelTag
          label={copy.reel.labels.fals}
          name={copy.reel.name}
          verdict="fals"
        />
      </div>
    </div>
  );
}

function HowItWorks() {
  const { howItWorks } = copy;
  const { ref, isShown } = useRevealOnScroll<HTMLOListElement>();
  return (
    <section
      aria-labelledby="com-funciona"
      className={`${pageGutter} flex flex-col gap-12 py-20 md:py-[120px]`}
    >
      <SectionHeader
        eyebrow={howItWorks.eyebrow}
        id="com-funciona"
        title={howItWorks.title}
      />
      <CutFilm />
      <ol className="grid gap-5 md:grid-cols-3" data-shown={isShown} ref={ref}>
        {howItWorks.steps.map((step, index) => (
          <li
            className="reveal-item flex flex-col gap-6 rounded-panel border border-line bg-white p-4 pb-7"
            key={step.number}
            style={delayStyle(index * 160)}
          >
            <StepVisual step={index} />
            <div className="flex flex-col gap-2 px-3">
              <p className="text-[13px] font-bold tracking-[1.5px] text-fusta">
                {step.number}
              </p>
              <h3 className="font-display text-[19px] font-bold tracking-[-0.4px]">
                {step.title}
              </h3>
              <p className="text-[14px] leading-[20px] text-grey">
                {step.text}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Verdicts() {
  const { verdicts, reel } = copy;
  const { ref, isShown } = useRevealOnScroll<HTMLUListElement>();
  return (
    <section
      aria-labelledby="veredictes"
      className="relative overflow-hidden bg-ampolla"
    >
      <img
        alt=""
        className="pointer-events-none absolute -top-24 -right-24 w-[420px] md:w-[582px]"
        loading="lazy"
        src={halftoneCorner}
      />
      <div
        className={`${pageGutter} relative flex flex-col gap-12 py-20 md:py-[120px]`}
      >
        <div className="flex max-w-[640px] flex-col gap-6">
          <SectionHeader
            eyebrow={verdicts.eyebrow}
            id="veredictes"
            onDark
            title={verdicts.title}
          />
          <p className="text-base leading-[24px] text-white/75">
            {verdicts.text}
          </p>
        </div>
        <ul
          className="grid gap-5 md:grid-cols-3"
          data-shown={isShown}
          ref={ref}
        >
          {verdicts.items.map((item, index) => (
            <li
              className="reveal-item flex flex-col gap-5 rounded-panel border border-white/10 bg-white/6 p-6 text-white"
              key={item.verdict}
              style={delayStyle(index * 160)}
            >
              <ReelTag
                label={reel.labels[item.verdict]}
                name={reel.name}
                verdict={item.verdict}
              />
              <div className="flex flex-col gap-1">
                <h3 className="font-display text-[22px] font-bold tracking-[-0.5px]">
                  {reel.titles[item.verdict]}
                </h3>
                <p className="text-[15px] leading-[22px] text-white/75">
                  {item.meaning}
                </p>
              </div>
              <blockquote className="mt-auto flex flex-col gap-2 border-t border-white/10 pt-5">
                <p className="font-bold">«{item.claim}»</p>
                <p className="text-[14px] leading-[20px] text-white/75">
                  {item.reason}
                </p>
                <p className="text-[13px] text-white/50">{item.source}</p>
              </blockquote>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function FlowArrow() {
  return (
    <ArrowRight
      aria-hidden="true"
      className="mx-auto shrink-0 rotate-90 self-center text-grey md:rotate-0"
      size={22}
    />
  );
}

function FactBase() {
  const { factBase } = copy;
  const { claim, base, search, result } = factBase;
  const { ref, isShown } = useRevealOnScroll<HTMLOListElement>();
  return (
    <section
      aria-labelledby="base-de-fets"
      className={`${pageGutter} flex flex-col gap-12 py-20 md:py-[120px]`}
    >
      <SectionHeader
        eyebrow={factBase.eyebrow}
        id="base-de-fets"
        title={factBase.title}
      />
      <ol
        className="flex flex-col gap-3 md:flex-row md:items-stretch"
        data-shown={isShown}
        ref={ref}
      >
        <li
          className="reveal-item flex flex-col justify-center gap-4 rounded-panel border border-line bg-white p-6 md:w-[22%]"
          style={delayStyle(0)}
        >
          <Quote aria-hidden="true" className="text-fusta" size={24} />
          <p className="text-[13px] font-bold tracking-[1.5px] text-grey uppercase">
            {claim.label}
          </p>
          <p className="font-display text-[22px] leading-[1.15] font-bold tracking-[-0.5px]">
            {claim.text}
          </p>
        </li>
        <FlowArrow />
        <li
          className="reveal-item flex flex-1 flex-col gap-4 rounded-panel border border-line bg-white p-6"
          style={delayStyle(160)}
        >
          <Database aria-hidden="true" className="text-ampolla" size={24} />
          <div className="flex flex-col gap-1">
            <h3 className="font-display text-[19px] font-bold tracking-[-0.4px]">
              {base.title}
            </h3>
            <p className="text-[14px] leading-[20px] text-grey">{base.text}</p>
          </div>
          <ul className="flex flex-col gap-2 opacity-50">
            {base.sources.map((source) => (
              <SourceRow
                icon={Database}
                key={source.title}
                source={source}
                surface="paper"
              />
            ))}
          </ul>
          <p className="mt-auto flex items-center gap-2 text-[14px] font-medium text-grey">
            <CircleX aria-hidden="true" size={18} />
            {base.status}
          </p>
        </li>
        <FlowArrow />
        <li
          className="reveal-item flex flex-1 flex-col gap-4 rounded-panel bg-ampolla p-6 text-white"
          style={delayStyle(320)}
        >
          <Search aria-hidden="true" className="text-fusta-light" size={24} />
          <div className="flex flex-col gap-1">
            <h3 className="font-display text-[19px] font-bold tracking-[-0.4px]">
              {search.title}
            </h3>
            <p className="text-[14px] leading-[20px] text-white/75">
              {search.text}
            </p>
          </div>
          <ul className="flex flex-col gap-2 text-ink">
            {search.sources.map((source) => (
              <SourceRow
                icon={Search}
                key={source.title}
                source={source}
                surface="white"
              />
            ))}
          </ul>
          <p className="mt-auto flex items-center gap-2 text-[14px] font-medium text-fusta-light">
            <CircleCheck aria-hidden="true" size={18} />
            {search.status}
          </p>
        </li>
        <FlowArrow />
        <li
          className="reveal-item flex flex-col justify-center gap-4 rounded-panel border-2 border-fals bg-white p-6 md:w-[22%]"
          style={delayStyle(480)}
        >
          <p className="text-[13px] font-bold tracking-[1.5px] text-grey uppercase">
            {result.label}
          </p>
          <div className="flex items-center gap-3">
            <VerdictChip
              label={copy.reel.labels[result.verdict]}
              verdict={result.verdict}
            />
            <p className="text-[13px] text-grey">{result.meta}</p>
          </div>
          <p className="text-[15px] leading-[22px]">{result.text}</p>
        </li>
      </ol>
    </section>
  );
}

function Faq() {
  const { faq } = copy;
  return (
    <section
      aria-labelledby="preguntes"
      className={`${pageGutter} flex flex-col gap-12 py-20 md:py-[120px] lg:flex-row lg:gap-20`}
    >
      <div className="flex flex-col gap-6 lg:w-[420px] lg:shrink-0">
        <SectionHeader eyebrow={faq.eyebrow} id="preguntes" title={faq.title} />
        <p className="text-base leading-[24px] text-grey">{faq.text}</p>
      </div>
      <ul className="flex-1 border-t border-line">
        {faq.items.map((item) => (
          <li className="border-b border-line" key={item.question}>
            {item.answer === null ? (
              <p className="py-6 font-display text-2xl font-bold tracking-[-0.6px]">
                {item.question}
              </p>
            ) : (
              <details className="group" open={item.open}>
                <summary className="flex cursor-pointer list-none items-center justify-between gap-6 py-6 [&::-webkit-details-marker]:hidden">
                  <span className="font-display text-2xl font-bold tracking-[-0.6px]">
                    {item.question}
                  </span>
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-full border border-line bg-white text-ink group-open:border-ampolla group-open:bg-ampolla group-open:text-white">
                    <Plus
                      aria-hidden="true"
                      className="group-open:hidden"
                      size={18}
                    />
                    <Minus
                      aria-hidden="true"
                      className="hidden group-open:block"
                      size={18}
                    />
                  </span>
                </summary>
                <p className="max-w-[720px] pb-6 text-base leading-[24px] text-grey">
                  {item.answer}
                </p>
              </details>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function FinalCta() {
  const { finalCta } = copy;
  return (
    <section aria-labelledby="descarrega" className="relative overflow-hidden">
      <img
        alt=""
        className="pointer-events-none absolute inset-x-0 bottom-0 w-full md:h-[320px] md:object-cover md:object-bottom"
        loading="lazy"
        src={halftoneWaveCta}
      />
      <div
        className={`${pageGutter} relative flex min-h-[620px] flex-col items-center gap-8 pt-24 pb-48 text-center`}
      >
        <img alt="" className="h-20 w-auto" src={symbolOnLight} />
        <h2
          className="max-w-[640px] font-display text-[26px] leading-[1.08] font-bold tracking-[-0.8px] md:text-[34px] md:tracking-[-1.1px]"
          id="descarrega"
        >
          {finalCta.title}
        </h2>
        <div className="flex flex-wrap justify-center gap-3">
          <DownloadButtons tone="ink" />
        </div>
      </div>
    </section>
  );
}

function Footer() {
  const { footer } = copy;
  return (
    <footer className="bg-ampolla-3 text-white">
      <div className={`${pageGutter} flex flex-col gap-12 pt-[72px] pb-10`}>
        <div className="flex flex-col gap-12 lg:flex-row lg:justify-between">
          <div className="flex flex-col gap-4">
            <img
              alt="Falç"
              className="h-14 w-auto self-start"
              src={wordmarkOnDark}
            />
            <p className="text-[14px] text-white/70">{footer.tagline}</p>
          </div>
          <div className="grid grid-cols-2 gap-10 lg:gap-20">
            {footer.columns.map((column) => (
              <div className="flex flex-col gap-3" key={column.title}>
                <p className="text-[13px] font-bold tracking-[1.5px] text-fusta-light uppercase">
                  {column.title}
                </p>
                <ul className="flex flex-col gap-2 text-[14px] text-white/80">
                  {column.links.map((link) => (
                    <li key={link}>
                      <a
                        className="transition-colors hover:text-white"
                        href={footerLinkTargets[link]}
                      >
                        {link}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
        <p className="border-t border-white/12 pt-6 text-sm text-white/50">
          {footer.copyright}
        </p>
      </div>
    </footer>
  );
}

export function Landing() {
  return (
    <div className="min-h-dvh bg-paper font-ui text-ink antialiased">
      <Nav />
      <main>
        <Hero />
        <Stats />
        <HowItWorks />
        <Verdicts />
        <FactBase />
        <Faq />
        <FinalCta />
      </main>
      <Footer />
    </div>
  );
}
