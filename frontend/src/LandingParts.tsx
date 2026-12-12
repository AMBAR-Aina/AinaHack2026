import {
  ArrowUpRight,
  ChevronRight,
  Database,
  type LucideIcon,
  Share2,
} from "lucide-react";
import {
  type ComponentType,
  type CSSProperties,
  type ReactNode,
  type RefObject,
  useEffect,
  useRef,
  useState,
} from "react";
import { siAndroid, siApple } from "simple-icons";
import symbolOnDarkNoDot from "../../Brand/logo/symbol/svg/falc-symbol-on-dark-nodot.svg";
import type { ReelSource, Source, Verdict } from "./landingCopy";

type VerdictTone = {
  onLight: string;
  onVideo: string;
  dot: string;
  dotOnVideo: string;
  title: string;
  chipOnLight: string;
  chipOnVideo: string;
  highlight: string;
};

const verdictTones = {
  fals: {
    onLight:
      "text-[color-mix(in_oklab,var(--color-fals)_75%,var(--color-ink))]",
    onVideo: "text-fals",
    dot: "bg-fals",
    dotOnVideo: "bg-fals",
    title: "text-fals",
    chipOnLight: "bg-fals/12",
    chipOnVideo: "bg-fals/20",
    highlight: "bg-fals",
  },
  enganyos: {
    onLight:
      "text-[color-mix(in_oklab,var(--color-enganyos)_75%,var(--color-ink))]",
    onVideo: "text-enganyos-video",
    dot: "bg-enganyos",
    dotOnVideo: "bg-enganyos-video",
    title: "text-enganyos",
    chipOnLight: "bg-enganyos/12",
    chipOnVideo: "bg-enganyos-video/20",
    highlight: "bg-enganyos-video",
  },
  cert: {
    onLight:
      "text-[color-mix(in_oklab,var(--color-cert)_75%,var(--color-ink))]",
    onVideo: "text-cert-video",
    dot: "bg-cert",
    dotOnVideo: "bg-cert-video",
    title: "text-cert",
    chipOnLight: "bg-cert/12",
    chipOnVideo: "bg-cert-video/20",
    highlight: "bg-cert-video",
  },
} as const satisfies Record<Verdict, VerdictTone>;

const trafficLightOrder = ["fals", "enganyos", "cert"] as const;

export const pageGutter = "mx-auto w-full max-w-[1520px] px-6 md:px-14";

export function delayStyle(
  delayMs: number,
): CSSProperties & Record<"--delay", string> {
  return { "--delay": `${delayMs}ms` };
}

export function useRevealOnScroll<T extends Element>(): {
  ref: RefObject<T | null>;
  isShown: boolean;
} {
  const ref = useRef<T | null>(null);
  const [isShown, setIsShown] = useState(false);
  useEffect(() => {
    const element = ref.current;
    if (element) {
      const observer = new IntersectionObserver(
        ([entry]) => {
          if (entry?.isIntersecting) {
            setIsShown(true);
            observer.disconnect();
          }
        },
        { threshold: 0.2 },
      );
      observer.observe(element);
      return () => observer.disconnect();
    }
    return undefined;
  }, []);
  return { ref, isShown };
}

export function SectionHeader({
  eyebrow,
  title,
  onDark = false,
  id,
}: {
  eyebrow: string;
  title: string;
  onDark?: boolean;
  id: string;
}) {
  return (
    <div className="flex max-w-[820px] flex-col gap-3.5">
      <p
        className={`text-[13px] font-bold uppercase tracking-[1.5px] ${onDark ? "text-fusta-light" : "text-fusta"}`}
      >
        {eyebrow}
      </p>
      <h2
        className={`font-display text-[24px] leading-[1.1] font-bold tracking-[-0.6px] md:text-[30px] md:tracking-[-0.9px] ${onDark ? "text-white" : "text-ink"}`}
        id={id}
      >
        {title}
      </h2>
    </div>
  );
}

export const buttonToneClasses = {
  primary: "button-primary",
  secondary: "button-secondary",
  ink: "button-dark hover:bg-ampolla-3",
} as const;

export type ButtonTone = keyof typeof buttonToneClasses;

type ButtonIconProps = {
  "aria-hidden": "true";
  size: number;
  strokeWidth: number;
};

function brandLogo(path: string): ComponentType<ButtonIconProps> {
  return function BrandLogo({ size }: ButtonIconProps) {
    return (
      <svg
        aria-hidden="true"
        fill="currentColor"
        height={size}
        viewBox="0 0 24 24"
        width={size}
      >
        <path d={path} />
      </svg>
    );
  };
}

export const AppleLogo = brandLogo(siApple.path);
export const AndroidLogo = brandLogo(siAndroid.path);

export function ButtonLink({
  href,
  icon: Icon,
  tone,
  children,
}: {
  href: string;
  icon: ComponentType<ButtonIconProps>;
  tone: ButtonTone;
  children: ReactNode;
}) {
  return (
    <a className={buttonToneClasses[tone]} href={href}>
      <Icon aria-hidden="true" size={16} strokeWidth={2} />
      {children}
    </a>
  );
}

export function VerdictChip({
  verdict,
  label,
  onVideo = false,
}: {
  verdict: Verdict;
  label: string;
  onVideo?: boolean;
}) {
  const tone = verdictTones[verdict];
  return (
    <span
      className={`label inline-flex items-center gap-1.5 rounded-chip px-2.5 py-[5px] whitespace-nowrap ${onVideo ? `${tone.chipOnVideo} ${tone.onVideo}` : `${tone.chipOnLight} ${tone.onLight}`}`}
    >
      <span
        aria-hidden="true"
        className={`size-[7px] rounded-full ${onVideo ? tone.dotOnVideo : tone.dot}`}
      />
      {label}
    </span>
  );
}

const pixelLightPath =
  "M.29 3.49h2.62v2.62h-2.62zM.29 6.69h2.62v2.62h-2.62zM.29 9.89h2.62v2.62h-2.62zM3.49 .29h2.62v2.62h-2.62zM3.49 3.49h2.62v2.62h-2.62zM3.49 6.69h2.62v2.62h-2.62zM3.49 9.89h2.62v2.62h-2.62zM3.49 13.09h2.62v2.62h-2.62zM6.69 .29h2.62v2.62h-2.62zM6.69 3.49h2.62v2.62h-2.62zM6.69 6.69h2.62v2.62h-2.62zM6.69 9.89h2.62v2.62h-2.62zM6.69 13.09h2.62v2.62h-2.62zM9.89 .29h2.62v2.62h-2.62zM9.89 3.49h2.62v2.62h-2.62zM9.89 6.69h2.62v2.62h-2.62zM9.89 9.89h2.62v2.62h-2.62zM9.89 13.09h2.62v2.62h-2.62zM13.09 3.49h2.62v2.62h-2.62zM13.09 6.69h2.62v2.62h-2.62zM13.09 9.89h2.62v2.62h-2.62z";

function PixelLight({ verdict, isLit }: { verdict: Verdict; isLit: boolean }) {
  return (
    <svg
      aria-hidden="true"
      className={`size-3.5 ${isLit ? `traffic-light-lit ${verdictTones[verdict].onVideo}` : "text-[#4A4A48]"}`}
      fill="currentColor"
      viewBox="0 0 16 16"
    >
      <path d={pixelLightPath} />
    </svg>
  );
}

export function ReelTag({
  verdict,
  name,
  label,
}: {
  verdict: Verdict;
  name: string;
  label: string;
}) {
  return (
    <span className="inline-flex h-10 w-fit items-center rounded-[20px] bg-black/86 pr-3.5 pl-3 text-white shadow-float">
      <img alt="" className="h-[19px] w-auto" src={symbolOnDarkNoDot} />
      <span className="ml-1.5 text-base font-bold">{name}</span>
      <span aria-hidden="true" className="mx-2.5 h-4 w-px bg-white/25" />
      <span className="flex gap-[3px]">
        {trafficLightOrder.map((light) => (
          <PixelLight isLit={light === verdict} key={light} verdict={light} />
        ))}
      </span>
      <span
        className={`ml-2.5 text-[13px] font-bold tracking-[0.1em] uppercase ${verdictTones[verdict].onVideo}`}
      >
        {label}
      </span>
    </span>
  );
}

export function ReelCard({
  verdict,
  title,
  claim,
  dataLabel,
  reason,
  source,
  openLabel,
  shareLabel,
}: {
  verdict: Verdict;
  title: string;
  claim: string;
  dataLabel: string;
  reason: string;
  source: ReelSource;
  openLabel: string;
  shareLabel: string;
}) {
  return (
    <article className="flex flex-col rounded-[24px] bg-paper p-5 text-ink shadow-float">
      <p
        className={`text-xs font-bold tracking-[0.1em] uppercase ${verdictTones[verdict].title}`}
      >
        {title}
      </p>
      <p className="mt-2 text-2xl font-bold">{claim}</p>
      <div className="mt-4 flex gap-3">
        <span aria-hidden="true" className="w-[3px] shrink-0 bg-ampolla" />
        <div className="flex flex-col gap-0.5">
          <p className="text-[11px] font-bold tracking-[0.1em] text-ampolla uppercase">
            {dataLabel}
          </p>
          <p className="text-[15px]">{reason}</p>
        </div>
      </div>
      <div className="mt-4 flex items-center gap-3.5 rounded-[14px] bg-white p-3.5">
        <Database
          aria-hidden="true"
          className="shrink-0 text-ampolla"
          size={22}
        />
        <div className="flex min-w-0 flex-1 flex-col">
          <p className="truncate text-[15px]">{source.title}</p>
          <p className="truncate text-[13px] text-grey">{source.host}</p>
        </div>
        <ChevronRight
          aria-hidden="true"
          className="shrink-0 text-grey"
          size={18}
        />
      </div>
      <div className="mt-3 grid h-12 grid-cols-2 gap-2.5 text-[15px]">
        <span className="flex items-center justify-center gap-2.5 rounded-[10px] bg-ampolla text-white">
          <ArrowUpRight aria-hidden="true" size={18} />
          {openLabel}
        </span>
        <span className="flex items-center justify-center gap-2.5 rounded-[10px] border border-line bg-white">
          <Share2 aria-hidden="true" size={18} />
          {shareLabel}
        </span>
      </div>
    </article>
  );
}

export function ClaimCard({
  verdict,
  name,
  label,
  before,
  flagged,
  after,
}: {
  verdict: Verdict;
  name: string;
  label: string;
  before: string;
  flagged: string;
  after: string;
}) {
  return (
    <figure className="flex w-fit flex-col gap-2.5">
      <figcaption>
        <ReelTag label={label} name={name} verdict={verdict} />
      </figcaption>
      <blockquote className="rounded-card bg-glass px-[18px] py-3.5 text-base font-bold text-white shadow-float backdrop-blur-xl">
        {before}{" "}
        <mark
          className={`rounded px-[5px] text-white ${verdictTones[verdict].highlight}`}
        >
          {flagged}
        </mark>
        {after.startsWith("»") ? after : ` ${after}`}
      </blockquote>
    </figure>
  );
}

export function SourceRow({
  icon: Icon,
  source,
  surface,
}: {
  icon: LucideIcon;
  source: Source;
  surface: "paper" | "white";
}) {
  return (
    <li
      className={`flex items-center gap-3 rounded-xl p-3.5 ${surface === "paper" ? "bg-paper" : "bg-white"}`}
    >
      <Icon aria-hidden="true" className="shrink-0 text-ampolla" size={18} />
      <div className="flex min-w-0 flex-1 flex-col">
        <p className="text-sm font-medium">{source.title}</p>
        <p className="text-xs text-grey">{source.meta}</p>
      </div>
      <ChevronRight
        aria-hidden="true"
        className="shrink-0 text-grey"
        size={16}
      />
    </li>
  );
}
