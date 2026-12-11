import {
  Apple,
  BarChart3,
  Bell,
  Database,
  Download,
  History,
  House,
  Link,
  Minus,
  Monitor,
  Music2,
  Play,
  Plus,
  Radio,
  ScanSearch,
  Search,
  Settings,
  Share2,
  Smartphone,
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
import {
  ButtonLink,
  ClaimCard,
  delayStyle,
  pageGutter,
  SectionHeader,
  SourceRow,
  useRevealOnScroll,
  VerdictBanner,
  VerdictChip,
} from "./LandingParts";
import { copy, type Verdict } from "./landingCopy";

const studioPath = "/studio";
const livePath = "/studio?tab=live";
const dashboardPath = "/studio?tab=tauler";
const navTargets = ["#com-funciona", "#base-de-fets", "#escriptori", "#peu"];
const heroCardPositions = [
  { left: "6.3%", top: "610px" },
  { left: "36.8%", top: "700px" },
  { left: "63.2%", top: "585px" },
];
const storeIcons = [Apple, Play, Monitor];
const storeTargets = ["#descarrega", "#descarrega", livePath];
const footerLinkTargets: Record<string, string> = {
  App: "#descarrega",
  Escriptori: livePath,
  "Base de fets": "#base-de-fets",
  "Com verifiquem": "#com-funciona",
  Contacte: "mailto:hola@falc.cat",
};

const contrastStepSources = [
  {
    icon: Database,
    source: {
      title: "Base de fets Falç",
      meta: "Idescat · Enquesta d'usos lingüístics 2023",
    },
  },
  {
    icon: Search,
    source: { title: "Cercador de fets", meta: "3 articles verificats" },
  },
];
const desktopNav = [
  { icon: House, label: "Inici", badge: null, active: true },
  { icon: History, label: "Historial", badge: "24", active: false },
  { icon: Database, label: "Base de fets", badge: null, active: false },
  { icon: Search, label: "Cercador", badge: null, active: false },
  { icon: Bell, label: "Avisos", badge: "3", active: false },
  { icon: Settings, label: "Ajustos", badge: null, active: false },
];
const desktopStats = [
  { value: "24", label: "verificats avui" },
  { value: "7", label: "falsos" },
  { value: "3", label: "enganyosos" },
  { value: "14", label: "certs" },
];
const desktopFeed: {
  icon: typeof Smartphone;
  claim: string;
  user: string;
  verdict: Verdict;
  label: string;
  time: string;
}[] = [
  {
    icon: Smartphone,
    claim: "«El 40% dels catalans no parla català»",
    user: "@laveritatcrua",
    verdict: "fals",
    label: "FALS",
    time: "ara",
  },
  {
    icon: Play,
    claim: "«El lloguer a Barcelona ha baixat un 20%»",
    user: "@pisosbcn",
    verdict: "enganyos",
    label: "ENGANYÓS",
    time: "fa 4 min",
  },
  {
    icon: Music2,
    claim: "«La Sagrada Família s'acaba el 2026»",
    user: "@turisme.cat",
    verdict: "context",
    label: "FALTA CONTEXT",
    time: "fa 12 min",
  },
  {
    icon: Smartphone,
    claim: "«El Barça té 5 Champions League»",
    user: "@culers",
    verdict: "cert",
    label: "CERT",
    time: "fa 20 min",
  },
  {
    icon: Play,
    claim: "«L'aigua de l'aixeta de BCN no és potable»",
    user: "@vidasana",
    verdict: "fals",
    label: "FALS",
    time: "fa 34 min",
  },
];

function verdictLabel(verdict: Verdict): string {
  const card = copy.hero.claimCards.find((claim) => claim.verdict === verdict);
  if (card === undefined) {
    throw new Error(`copy.json has no hero claim card labelled for ${verdict}`);
  }
  return card.label;
}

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
        <ButtonLink href={studioPath} icon={ScanSearch} tone="secondary">
          Studio
        </ButtonLink>
        <ButtonLink href="#descarrega" icon={Download} tone="primary">
          {copy.nav.cta}
        </ButtonLink>
      </div>
    </header>
  );
}

function Hero() {
  const { hero } = copy;
  return (
    <section aria-labelledby="hero-title" className="relative overflow-hidden">
      <img
        alt=""
        className="pointer-events-none absolute inset-x-0 bottom-0 w-full lg:h-[380px] lg:object-cover lg:object-bottom"
        src={halftoneWaveHero}
      />
      <div
        className={`${pageGutter} relative flex flex-col items-center pt-16 pb-56 text-center md:pt-24 lg:h-[880px] lg:pb-0`}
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
          <ButtonLink href={studioPath} icon={ScanSearch} tone="primary">
            {hero.primaryCta}
          </ButtonLink>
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
                  label={card.label}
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
  const banner = copy.verdicts.banners[0];
  return (
    <div className="flex h-[220px] items-center justify-center rounded-card bg-[#2E3A35] p-5">
      {banner === undefined ? null : (
        <div className="step-banner w-full">
          <VerdictBanner
            text={banner.text}
            title={banner.title}
            verdict={banner.verdict}
          />
        </div>
      )}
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
  const { verdicts } = copy;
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
        className={`${pageGutter} relative flex flex-col gap-12 py-20 md:py-[120px] lg:flex-row lg:items-center lg:justify-between`}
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
          className="flex w-full max-w-[420px] flex-col gap-3"
          data-shown={isShown}
          ref={ref}
        >
          {verdicts.banners.map((banner, index) => (
            <li
              className="reveal-item"
              data-from="right"
              key={banner.verdict}
              style={delayStyle(index * 180)}
            >
              <VerdictBanner
                text={banner.text}
                title={banner.title}
                verdict={banner.verdict}
              />
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function FactBase() {
  const { factBase } = copy;
  const { base, search } = factBase;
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
      <div className="grid gap-5 md:grid-cols-2">
        <article className="flex flex-col gap-5 rounded-panel border border-line bg-white p-8">
          <Database aria-hidden="true" className="text-ampolla" size={28} />
          <h3 className="font-display text-[19px] font-bold tracking-[-0.4px]">
            {base.title}
          </h3>
          <p className="text-[14px] leading-[20px] text-grey">{base.text}</p>
          <ul className="flex flex-col gap-2.5">
            {base.sources.map((source) => (
              <SourceRow
                icon={Database}
                key={source.title}
                source={source}
                surface="paper"
              />
            ))}
          </ul>
        </article>
        <article className="flex flex-col gap-5 rounded-panel bg-ampolla p-8 text-white">
          <Search aria-hidden="true" className="text-fusta-light" size={28} />
          <h3 className="font-display text-[19px] font-bold tracking-[-0.4px]">
            {search.title}
          </h3>
          <p className="text-[14px] leading-[20px] text-white/75">
            {search.text}
          </p>
          <div className="flex items-center gap-3 rounded-xl bg-white p-2 pl-4 text-ink">
            <Link aria-hidden="true" className="shrink-0 text-grey" size={18} />
            <p className="min-w-0 flex-1 truncate text-[14px] text-grey">
              {search.placeholder}
            </p>
            <ButtonLink href={studioPath} icon={ScanSearch} tone="primary">
              {search.button}
            </ButtonLink>
          </div>
          <div className="flex flex-col gap-3 rounded-xl bg-white/8 p-5">
            <div className="flex items-center gap-3">
              <VerdictChip
                label={verdictLabel(search.result.verdict)}
                onVideo
                verdict={search.result.verdict}
              />
              <p className="text-[13px] text-white/60">{search.result.meta}</p>
            </div>
            <p className="text-[14px] leading-[20px]">{search.result.text}</p>
          </div>
        </article>
      </div>
    </section>
  );
}

function DesktopWindow() {
  const detail = copy.verdicts.banners[0];
  return (
    <figure
      aria-label="Falç per a Mac i Windows"
      className="flex h-[760px] flex-col overflow-hidden rounded-card border border-line bg-paper shadow-[0_20px_60px_#0000001f]"
    >
      <div className="flex h-11 shrink-0 items-center gap-2 border-b border-line bg-paper-2 px-4">
        <span className="size-3 rounded-full bg-[#FF5F57]" />
        <span className="size-3 rounded-full bg-[#FEBC2E]" />
        <span className="size-3 rounded-full bg-[#28C840]" />
        <span className="flex-1 pr-[52px] text-center text-[13px] font-medium text-grey">
          Falç
        </span>
      </div>
      <div className="flex min-h-0 flex-1">
        <aside className="hidden w-[248px] shrink-0 flex-col gap-1 border-r border-line bg-paper-2 px-3.5 py-[22px] lg:flex">
          <img
            alt="Falç"
            className="mb-5 ml-2.5 h-[34px] w-auto self-start"
            src={wordmarkOnLight}
          />
          {desktopNav.map((item) => (
            <p
              className={`flex items-center gap-3 rounded-[10px] px-3 py-2.5 text-sm ${item.active ? "bg-white font-medium text-ink" : "text-grey"}`}
              key={item.label}
            >
              <item.icon aria-hidden="true" size={18} />
              {item.label}
              {item.badge === null ? null : (
                <span className="ml-auto rounded-full bg-ampolla px-2 text-xs font-bold text-white">
                  {item.badge}
                </span>
              )}
            </p>
          ))}
          <div className="mt-auto flex flex-col gap-2 rounded-card bg-ampolla p-4 text-white">
            <p className="text-[11px] font-bold tracking-[1.2px]">FALÇ ACTIU</p>
            <p className="text-xs text-white/70">
              Escoltant el navegador i 2 apps
            </p>
            <img alt="" className="mt-1 w-full" src={dotWaveformOnDark} />
          </div>
        </aside>
        <div className="flex min-w-0 flex-1 flex-col gap-5 p-6 md:p-8">
          <div className="flex flex-col gap-1">
            <p className="font-display text-[32px] font-bold tracking-[-0.8px]">
              Bon dia
            </p>
            <p className="text-sm text-grey">
              Avui has vist 24 vídeos amb afirmacions. 10 no eren del tot
              certes.
            </p>
          </div>
          <div className="flex items-center gap-3 rounded-xl border border-line bg-white p-2 pl-4">
            <Link aria-hidden="true" className="shrink-0 text-grey" size={18} />
            <p className="min-w-0 flex-1 truncate text-sm text-grey">
              Enganxa l'enllaç d'un reel o escriu una afirmació…
            </p>
            <span className="inline-flex items-center gap-2 rounded-button bg-ampolla px-4 py-2.5 text-sm font-medium text-white">
              <ScanSearch aria-hidden="true" size={16} />
              Verifica
            </span>
          </div>
          <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {desktopStats.map((stat) => (
              <div
                className="flex flex-col rounded-xl border border-line bg-white p-4"
                key={stat.label}
              >
                <dt className="order-2 text-xs text-grey">{stat.label}</dt>
                <dd className="order-1 font-display text-[28px] font-bold">
                  {stat.value}
                </dd>
              </div>
            ))}
          </dl>
          <div className="flex min-h-0 flex-1 gap-5">
            <div className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-card border border-line bg-white">
              <p className="flex items-center gap-2 border-b border-line px-5 py-3.5 text-sm font-medium">
                <span className="size-2 rounded-full bg-fals" />
                Activitat en directe
              </p>
              <ul className="divide-y divide-line">
                {desktopFeed.map((row) => (
                  <li
                    className="flex items-center gap-3 px-5 py-3"
                    key={row.claim}
                  >
                    <row.icon
                      aria-hidden="true"
                      className="shrink-0 text-grey"
                      size={18}
                    />
                    <div className="flex min-w-0 flex-1 flex-col">
                      <p className="truncate text-sm font-medium">
                        {row.claim}
                      </p>
                      <p className="text-xs text-grey">{row.user}</p>
                    </div>
                    <VerdictChip label={row.label} verdict={row.verdict} />
                    <p className="hidden w-16 text-right text-xs text-grey sm:block">
                      {row.time}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
            <div className="hidden w-[300px] shrink-0 flex-col gap-4 rounded-card border border-line bg-white p-5 xl:flex">
              {detail === undefined ? null : (
                <VerdictBanner
                  text={detail.text}
                  title={detail.title}
                  verdict={detail.verdict}
                />
              )}
              <p className="font-display text-base font-bold tracking-[-0.4px]">
                La xifra del 40% és inventada
              </p>
              <div className="flex flex-col gap-1 rounded-xl bg-paper p-4">
                <p className="text-[11px] font-bold tracking-[1.2px] text-grey">
                  QUÈ DIUEN LES DADES
                </p>
                <p className="text-sm">
                  El 81% de la població entén i parla català (Idescat, 2023).
                </p>
              </div>
              <ul className="flex flex-col gap-2">
                <SourceRow
                  icon={Database}
                  source={{
                    title: "Base de fets Falç",
                    meta: "Idescat · EULP 2023",
                  }}
                  surface="paper"
                />
                <SourceRow
                  icon={Search}
                  source={{
                    title: "Cercador de fets",
                    meta: "3 articles verificats",
                  }}
                  surface="paper"
                />
              </ul>
              <span className="mt-auto inline-flex items-center justify-center gap-2 rounded-button bg-ampolla px-4 py-3 text-sm font-medium text-white">
                <Share2 aria-hidden="true" size={16} />
                Comparteix la verificació
              </span>
            </div>
          </div>
        </div>
      </div>
    </figure>
  );
}

function Desktop() {
  return (
    <section aria-labelledby="escriptori" className="bg-paper-2">
      <div className={`${pageGutter} flex flex-col gap-12 py-20 md:py-[120px]`}>
        <div className="flex flex-wrap items-end justify-between gap-6">
          <SectionHeader
            eyebrow={copy.desktop.eyebrow}
            id="escriptori"
            title={copy.desktop.title}
          />
          <div className="flex flex-wrap gap-3">
            <ButtonLink href={livePath} icon={Radio} tone="primary">
              Obre en directe
            </ButtonLink>
            <ButtonLink href={dashboardPath} icon={BarChart3} tone="secondary">
              Explora el tauler
            </ButtonLink>
          </div>
        </div>
        <DesktopWindow />
      </div>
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
          <ButtonLink href={studioPath} icon={ScanSearch} tone="primary">
            Obre Falç Studio
          </ButtonLink>
          {finalCta.stores.map((store, index) => (
            <ButtonLink
              href={storeTargets[index] ?? "#descarrega"}
              icon={storeIcons[index] ?? Download}
              key={store}
              tone="ink"
            >
              {store}
            </ButtonLink>
          ))}
        </div>
      </div>
    </section>
  );
}

function Footer() {
  const { footer } = copy;
  return (
    <footer className="bg-ampolla-3 text-white" id="peu">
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
          <div className="grid grid-cols-2 gap-10 sm:grid-cols-3 lg:gap-20">
            {footer.columns.map((column) => (
              <div className="flex flex-col gap-3" key={column.title}>
                <p className="text-[13px] font-bold tracking-[1.5px] text-fusta-light uppercase">
                  {column.title}
                </p>
                <ul className="flex flex-col gap-2 text-[14px] text-white/80">
                  {column.links.map((link) => {
                    const href = footerLinkTargets[link];
                    return (
                      <li key={link}>
                        {href === undefined ? (
                          link
                        ) : (
                          <a
                            className="transition-colors hover:text-white"
                            href={href}
                          >
                            {link}
                          </a>
                        )}
                      </li>
                    );
                  })}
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
        <Desktop />
        <Faq />
        <FinalCta />
      </main>
      <Footer />
    </div>
  );
}
