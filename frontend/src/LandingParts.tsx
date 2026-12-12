import { ChevronRight, type LucideIcon } from "lucide-react";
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
import type { Source, Verdict } from "./landingCopy";

type VerdictTone = {
  onLight: string;
  onVideo: string;
  dot: string;
  dotOnVideo: string;
  border: string;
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
    border: "border-fals",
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
    border: "border-enganyos-video",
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
    border: "border-cert-video",
    chipOnLight: "bg-cert/12",
    chipOnVideo: "bg-cert-video/20",
    highlight: "bg-cert-video",
  },
  context: {
    onLight:
      "text-[color-mix(in_oklab,var(--color-context)_75%,var(--color-ink))]",
    onVideo: "text-context",
    dot: "bg-context",
    dotOnVideo: "bg-context",
    border: "border-context",
    chipOnLight: "bg-context/12",
    chipOnVideo: "bg-context/20",
    highlight: "bg-context",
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

export function TrafficLight({ verdict }: { verdict: Verdict }) {
  return (
    <span
      aria-hidden="true"
      className="flex shrink-0 flex-col gap-1 rounded-full bg-black px-1 py-[5px]"
    >
      {trafficLightOrder.map((light) => (
        <span
          className={`size-[9px] rounded-full ${light === verdict ? `traffic-light-lit ${verdictTones[light].dotOnVideo}` : "bg-[#3A3A3A]"}`}
          key={light}
        />
      ))}
    </span>
  );
}

export function VerdictBanner({
  verdict,
  title,
  text,
}: {
  verdict: Verdict;
  title: string;
  text: string;
}) {
  const tone = verdictTones[verdict];
  return (
    <div
      className={`flex w-full items-center gap-3 rounded-card border-2 bg-glass px-3.5 py-3 backdrop-blur-xl ${tone.border}`}
    >
      <TrafficLight verdict={verdict} />
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <p className={`text-sm font-bold ${tone.onVideo}`}>{title}</p>
        <p className="text-[12.5px] text-white/85">{text}</p>
      </div>
      <ChevronRight
        aria-hidden="true"
        className="shrink-0 text-white/60"
        size={16}
      />
    </div>
  );
}

export function ClaimCard({
  verdict,
  label,
  before,
  flagged,
  after,
}: {
  verdict: Verdict;
  label: string;
  before: string;
  flagged: string;
  after: string;
}) {
  return (
    <figure className="flex w-fit flex-col gap-2.5 rounded-card bg-glass px-[18px] py-3.5 shadow-float backdrop-blur-xl">
      <figcaption className="flex items-center gap-2">
        <img alt="" className="h-[17px] w-auto" src={symbolOnDarkNoDot} />
        <span className="font-display text-[13px] font-bold text-white">
          falç
        </span>
        <VerdictChip label={label} onVideo verdict={verdict} />
      </figcaption>
      <blockquote className="text-base font-bold text-white">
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
