import gsap from "gsap";
import { useEffect, useRef, useState } from "react";
import lightListening from "../../Brand/graphics/pixel-light/falc-light-escoltant.svg";
import lightFalse from "../../Brand/graphics/pixel-light/falc-light-fals.svg";
import pulseFrame1 from "../../Brand/graphics/pixel-pulse/falc-pulse-frame-1.svg";
import pulseFrame2 from "../../Brand/graphics/pixel-pulse/falc-pulse-frame-2.svg";
import pulseFrame3 from "../../Brand/graphics/pixel-pulse/falc-pulse-frame-3.svg";
import pulseFrame4 from "../../Brand/graphics/pixel-pulse/falc-pulse-frame-4.svg";
import pulseFrame5 from "../../Brand/graphics/pixel-pulse/falc-pulse-frame-5.svg";
import semaphoreFalse from "../../Brand/graphics/semaphore/falc-semaphore-fals.svg";
import halftoneWaveHero from "../../Brand/graphics/svg/falc-halftone-wave-hero.svg";
import slashTrail from "../../Brand/graphics/svg/falc-slash-trail.svg";
import reelFootage from "../../Brand/graphics/video/falc-reel-sagrada.mp4";
import symbolOnDark from "../../Brand/logo/symbol/svg/falc-symbol-on-dark.svg";
import symbolOnDarkNoDot from "../../Brand/logo/symbol/svg/falc-symbol-on-dark-nodot.svg";
import "./CutFilm.css";

const stageWidthPixels = 1920;
const stageHeightPixels = 1080;
const loopSeconds = 10.4;
const stillFrameSeconds = 7.9;
const footagePlaybackRate = 0.7;
const pulseFrames = [
  pulseFrame1,
  pulseFrame2,
  pulseFrame3,
  pulseFrame4,
  pulseFrame5,
];
const claimWords = [
  ["El", "40%", "dels", "catalans"],
  ["no", "parla", "català"],
];

function ClaimCaption({ isFlagWord }: { isFlagWord: boolean }) {
  return (
    <p className="film-caption">
      {claimWords.map((line, lineIndex) => (
        <span key={line.join(" ")}>
          {lineIndex > 0 && <br />}
          {line.map((word, wordIndex) => (
            <span key={word}>
              {wordIndex > 0 && " "}
              <span
                className={`film-word ${word === "40%" ? "film-flag" : ""} ${isFlagWord && word === "40%" ? "film-claim-flag" : ""}`}
              >
                {word}
              </span>
            </span>
          ))}
        </span>
      ))}
    </p>
  );
}

function ReelChrome() {
  return (
    <div className="film-layer">
      <div className="film-shade" />
      <div className="film-status">
        <span>9:41</span>
        <span className="film-status-icons">
          <svg
            aria-hidden="true"
            fill="#fff"
            height="26"
            viewBox="0 0 20 13"
            width="40"
          >
            <rect height="5" rx="1" width="3.5" x="0" y="8" />
            <rect height="7.5" rx="1" width="3.5" x="5.5" y="5.5" />
            <rect height="10" rx="1" width="3.5" x="11" y="3" />
            <rect height="13" rx="1" width="3.5" x="16.5" y="0" />
          </svg>
          <svg
            aria-hidden="true"
            fill="none"
            height="26"
            viewBox="0 0 28 13"
            width="56"
          >
            <rect
              height="12"
              rx="3.5"
              stroke="#fff"
              strokeOpacity="0.5"
              width="23"
              x="0.5"
              y="0.5"
            />
            <rect fill="#fff" height="8" rx="2" width="16" x="2.5" y="2.5" />
          </svg>
        </span>
      </div>
      <div className="film-island" />
      <div className="film-rail">
        <div className="film-rail-item">
          <svg
            aria-hidden="true"
            fill="none"
            stroke="#fff"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="2"
            viewBox="0 0 24 24"
          >
            <path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z" />
          </svg>
          <span>48,2k</span>
        </div>
        <div className="film-rail-item">
          <svg
            aria-hidden="true"
            fill="none"
            stroke="#fff"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="2"
            viewBox="0 0 24 24"
          >
            <path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z" />
          </svg>
          <span>1.204</span>
        </div>
        <div className="film-rail-item">
          <svg
            aria-hidden="true"
            fill="none"
            stroke="#fff"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="2"
            viewBox="0 0 24 24"
          >
            <path d="m22 2-7 20-4-9-9-4Z" />
            <path d="M22 2 11 13" />
          </svg>
          <span>3.517</span>
        </div>
      </div>
      <div className="film-creator">
        <div className="film-creator-row">
          <span className="film-avatar" />
          <span>@dades.bcn</span>
        </div>
        <p className="film-creator-caption">
          Tres dades de Barcelona que no sabies
        </p>
      </div>
    </div>
  );
}

function buildTimeline(video: HTMLVideoElement): gsap.core.Timeline {
  const timeline = gsap.timeline({ paused: true, repeat: -1 });
  const showDuring = (
    selector: string,
    startSeconds: number,
    endSeconds: number,
  ) => {
    timeline.set(
      selector,
      { visibility: startSeconds === 0 ? "visible" : "hidden" },
      0,
    );
    timeline.set(selector, { visibility: "visible" }, startSeconds);
    timeline.set(selector, { visibility: "hidden" }, endSeconds);
  };
  const phoneOrigin = "222px 525px";

  timeline.call(
    () => {
      video.currentTime = 0;
      video.playbackRate = footagePlaybackRate;
    },
    [],
    0,
  );
  timeline.set(".film-content", { opacity: 1 }, 0);
  showDuring(".film-caption-layer", 0, 3.68);
  showDuring(".film-halves-layer", 3.68, 4.8);
  showDuring(".film-banner-layer", 5.8, loopSeconds);
  showDuring(".film-cut-layer", 3.6, 4.2);
  showDuring(".film-trail-layer", 3.35, 4.65);
  showDuring(".film-sickle-layer", 2.5, 4.6);
  showDuring(".film-verdict-layer", 4.2, 6.25);

  timeline.fromTo(
    ".film-phone",
    { y: 140, opacity: 0, scale: 1, x: 0, transformOrigin: phoneOrigin },
    { y: 0, opacity: 1, duration: 0.8, ease: "expo.out" },
    0,
  );
  timeline.fromTo(
    ".film-caption-layer .film-word",
    { opacity: 0, scale: 0.6, y: 20 },
    {
      opacity: 1,
      scale: 1,
      y: 0,
      duration: 0.22,
      ease: "back.out(2.2)",
      stagger: 0.1,
    },
    0.4,
  );
  timeline.fromTo(
    ".film-claim-flag",
    { backgroundColor: "rgba(255,255,255,0)" },
    {
      backgroundColor: "rgba(255,255,255,0.22)",
      duration: 0.3,
      ease: "power2.inOut",
    },
    1.5,
  );
  timeline.set(".film-light-false", { opacity: 0 }, 0);
  for (let index = 0; index < 14; index += 1) {
    timeline.set(
      ".film-light-listening",
      { opacity: index % 2 === 0 ? 1 : 0.3 },
      0.3 + index * 0.24,
    );
  }
  timeline.to(
    ".film-phone",
    { scale: 1.6, x: 0, y: -45, duration: 0.9, ease: "power3.inOut" },
    1.6,
  );

  timeline.fromTo(
    ".film-sickle",
    { x: 420, y: -460, rotation: 70, transformOrigin: "304.4px 758.8px" },
    { x: 0, y: 0, rotation: 30, duration: 0.6, ease: "expo.out" },
    2.5,
  );
  timeline.to(
    ".film-sickle",
    { rotation: -68, duration: 0.2, ease: "power2.in" },
    3.4,
  );
  timeline.to(
    ".film-sickle",
    { rotation: -150, duration: 0.3, ease: "power3.out" },
    3.6,
  );
  timeline.to(
    ".film-sickle",
    { x: 560, y: -800, rotation: -215, duration: 0.34, ease: "power3.in" },
    3.9,
  );

  timeline.set(
    ".film-trail",
    { rotation: 82.3, scaleX: -1, transformOrigin: "525.5px 525.5px" },
    0,
  );
  timeline.fromTo(
    ".film-trail-mask",
    { "--sweep": "0deg", opacity: 1 },
    { "--sweep": "98deg", duration: 0.2, ease: "power2.in" },
    3.4,
  );
  timeline.to(
    ".film-trail-mask",
    { "--sweep": "180deg", duration: 0.3, ease: "power3.out" },
    3.6,
  );
  timeline.to(
    ".film-trail-mask",
    { opacity: 0, duration: 0.5, ease: "power1.in" },
    3.84,
  );

  timeline.fromTo(
    ".film-cut",
    { scaleY: 0, rotation: -28.65, transformOrigin: "50% 0%", opacity: 1 },
    { scaleY: 1, duration: 0.08, ease: "none" },
    3.62,
  );
  timeline.to(
    ".film-cut",
    { opacity: 0, duration: 0.3, ease: "power2.in" },
    3.85,
  );

  timeline.fromTo(
    ".film-content",
    { x: 0 },
    { x: 10, duration: 0.04, ease: "power2.out" },
    3.68,
  );
  timeline.to(
    ".film-content",
    { x: 0, duration: 0.16, ease: "power2.out" },
    3.72,
  );

  timeline.fromTo(
    ".film-half-left",
    { x: 0, y: 0, rotation: 0, opacity: 1 },
    { x: -110, y: 20, rotation: -6, duration: 0.4, ease: "power3.out" },
    3.7,
  );
  timeline.fromTo(
    ".film-half-right",
    { x: 0, y: 0, rotation: 0, opacity: 1 },
    { x: 120, y: 50, rotation: 8, duration: 0.4, ease: "power3.out" },
    3.7,
  );
  timeline.to(
    ".film-half-left",
    { y: 900, rotation: -18, opacity: 0, duration: 0.5, ease: "power3.in" },
    4.1,
  );
  timeline.to(
    ".film-half-right",
    { y: 940, rotation: 22, opacity: 0, duration: 0.5, ease: "power3.in" },
    4.15,
  );

  timeline.set(".film-light-listening", { opacity: 0 }, 3.72);
  timeline.set(".film-light-false", { opacity: 1 }, 3.72);
  timeline.fromTo(
    ".film-pill",
    { clipPath: "inset(0px 364px 0px 0px round 38px)" },
    {
      clipPath: "inset(0px 120px 0px 0px round 38px)",
      duration: 0.4,
      ease: "expo.out",
    },
    3.72,
  );

  timeline.fromTo(
    ".film-dim",
    { opacity: 0 },
    { opacity: 0.8, duration: 0.25, ease: "power2.out" },
    4.15,
  );
  timeline.to(
    ".film-phone",
    { scale: 1.6, x: 0, y: 267, duration: 0.9, ease: "power3.inOut" },
    4.6,
  );
  timeline.to(
    ".film-dim",
    { opacity: 0, duration: 0.4, ease: "power2.inOut" },
    5.65,
  );

  timeline.fromTo(
    ".film-big-light",
    {
      opacity: 0,
      scale: 0.8,
      filter: "blur(10px)",
      x: 0,
      y: 0,
      transformOrigin: "50% 50%",
    },
    {
      opacity: 1,
      scale: 1,
      filter: "blur(0px)",
      duration: 0.35,
      ease: "expo.out",
    },
    4.22,
  );
  const pulseStartSeconds = 4.5;
  const pulseFrameSeconds = 0.12;
  gsap.utils.toArray<Element>(".film-pulse").forEach((frame, index) => {
    timeline.set(frame, { opacity: 0 }, 0);
    timeline.set(
      frame,
      { opacity: 1 },
      pulseStartSeconds + index * pulseFrameSeconds,
    );
    timeline.set(
      frame,
      { opacity: 0 },
      pulseStartSeconds + (index + 1) * pulseFrameSeconds,
    );
  });
  timeline.fromTo(
    ".film-big-letter",
    { opacity: 0, scale: 1.35, filter: "blur(10px)" },
    {
      opacity: 1,
      scale: 1,
      filter: "blur(0px)",
      duration: 0.28,
      ease: "expo.out",
      stagger: 0.06,
    },
    4.5,
  );
  timeline.to(
    ".film-big-letter",
    {
      opacity: 0,
      filter: "blur(10px)",
      duration: 0.2,
      ease: "power2.in",
      stagger: 0.03,
    },
    5.6,
  );
  timeline.to(
    ".film-big-light",
    {
      x: -241.9,
      y: -13.2,
      scale: 0.2036,
      duration: 0.55,
      ease: "power3.inOut",
    },
    5.65,
  );
  timeline.set(".film-big-light", { opacity: 0 }, 6.2);
  timeline.fromTo(
    ".film-banner-light",
    { opacity: 0 },
    { opacity: 1, duration: 0.01 },
    6.19,
  );
  timeline.fromTo(
    ".film-banner",
    { clipPath: "inset(33.5px 636px 142.5px 31px round 6px)" },
    {
      clipPath: "inset(0px 0px 0px 0px round 24px)",
      duration: 0.5,
      ease: "expo.out",
    },
    5.95,
  );
  timeline.fromTo(
    ".film-title-word",
    { opacity: 0, filter: "blur(6px)" },
    {
      opacity: 1,
      filter: "blur(0px)",
      duration: 0.13,
      ease: "power2.out",
      stagger: 0.067,
    },
    6.25,
  );
  timeline.fromTo(
    ".film-banner-word",
    { opacity: 0, filter: "blur(6px)" },
    {
      opacity: 1,
      filter: "blur(0px)",
      duration: 0.15,
      ease: "power2.out",
      stagger: 0.07,
    },
    6.6,
  );
  timeline.fromTo(
    ".film-source",
    { opacity: 0, filter: "blur(6px)" },
    { opacity: 1, filter: "blur(0px)", duration: 0.2, ease: "power2.out" },
    7.35,
  );
  timeline.fromTo(
    ".film-underline",
    { scaleX: 0, transformOrigin: "0% 50%" },
    { scaleX: 1, duration: 0.4, ease: "expo.out" },
    7.7,
  );
  timeline.to(
    ".film-phone",
    { scale: 1, x: 0, y: 0, duration: 0.9, ease: "power3.inOut" },
    8.3,
  );
  timeline.to(
    ".film-content",
    { opacity: 0, duration: 0.4, ease: "power2.in" },
    loopSeconds - 0.4,
  );
  return timeline;
}

export function CutFilm() {
  const frameRef = useRef<HTMLDivElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [stageScale, setStageScale] = useState(0);

  useEffect(() => {
    const frame = frameRef.current;
    if (frame) {
      const observer = new ResizeObserver(([entry]) => {
        if (entry) {
          const { width, height } = entry.contentRect;
          setStageScale(
            Math.max(width / stageWidthPixels, height / stageHeightPixels),
          );
        }
      });
      observer.observe(frame);
      return () => observer.disconnect();
    }
    return undefined;
  }, []);

  useEffect(() => {
    const frame = frameRef.current;
    const video = videoRef.current;
    if (frame && video) {
      const context = gsap.context(() => {
        const timeline = buildTimeline(video);
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
          timeline.seek(stillFrameSeconds);
        } else {
          const observer = new IntersectionObserver(
            ([entry]) => {
              if (entry?.isIntersecting) {
                timeline.play();
                void video.play();
              } else {
                timeline.pause();
                video.pause();
              }
            },
            { threshold: 0.3 },
          );
          observer.observe(frame);
          return () => observer.disconnect();
        }
        return undefined;
      }, frame);
      return () => context.revert();
    }
    return undefined;
  }, []);

  return (
    <div
      aria-hidden="true"
      className="film-frame mx-auto w-full max-w-[880px] rounded-panel"
      ref={frameRef}
    >
      <div
        className="film-stage"
        style={{ transform: `translate(-50%, -50%) scale(${stageScale})` }}
      >
        <div className="film-content">
          <img alt="" className="film-wave" src={halftoneWaveHero} />
          <div className="film-phone">
            <span
              className="film-side-button"
              style={{ left: -17, top: 168, height: 46 }}
            />
            <span
              className="film-side-button"
              style={{ left: -17, top: 246, height: 82 }}
            />
            <span
              className="film-side-button"
              style={{ left: -17, top: 346, height: 82 }}
            />
            <span
              className="film-side-button"
              style={{ right: -17, top: 270, height: 128 }}
            />
            <div className="film-display">
              <div className="film-screen">
                <video
                  className="film-video"
                  loop
                  muted
                  playsInline
                  preload="auto"
                  ref={videoRef}
                  src={reelFootage}
                />
                <ReelChrome />
                <div className="film-layer film-caption-layer">
                  <div className="film-caption-box">
                    <ClaimCaption isFlagWord />
                  </div>
                </div>
                <div className="film-layer film-halves-layer">
                  <div className="film-caption-box">
                    <div className="film-half film-half-left">
                      <ClaimCaption isFlagWord={false} />
                    </div>
                    <div className="film-half film-half-right">
                      <ClaimCaption isFlagWord={false} />
                    </div>
                  </div>
                </div>
                <div className="film-layer">
                  <div className="film-pill">
                    <div className="film-pill-closed">
                      <img
                        alt=""
                        className="film-pill-symbol"
                        src={symbolOnDark}
                      />
                      <span className="film-pill-name">falç</span>
                      <span className="film-pill-lights">
                        <img
                          alt=""
                          className="film-pill-light film-light-listening"
                          src={lightListening}
                        />
                        <img
                          alt=""
                          className="film-pill-light film-light-false"
                          src={lightFalse}
                        />
                      </span>
                    </div>
                    <div className="film-pill-open">
                      <span className="film-pill-divider" />
                      <img
                        alt=""
                        className="film-pill-semaphore"
                        src={semaphoreFalse}
                      />
                      <span className="film-pill-label">FALS</span>
                    </div>
                  </div>
                </div>
                <div className="film-layer film-banner-layer">
                  <div className="film-banner">
                    <div className="film-banner-head">
                      <img
                        alt=""
                        className="film-banner-light"
                        src={semaphoreFalse}
                      />
                      <span className="film-banner-title">
                        {["No", "t'ho", "creguis", "·", "Fals"].map((word) => (
                          <span key={word}>
                            <span className="film-title-word">{word}</span>{" "}
                          </span>
                        ))}
                      </span>
                    </div>
                    <p className="film-banner-text">
                      <span className="film-banner-word">El</span>{" "}
                      <span className="film-banner-word film-highlight">
                        81%
                        <span className="film-underline" />
                      </span>{" "}
                      {[
                        "de",
                        "la",
                        "població",
                        "entén",
                        "i",
                        "parla",
                        "català.",
                      ].map((word) => (
                        <span key={word}>
                          <span className="film-banner-word">{word}</span>{" "}
                        </span>
                      ))}
                    </p>
                    <p className="film-source">Font: Idescat · 2023</p>
                  </div>
                </div>
              </div>
            </div>
          </div>
          <div className="film-dim" />
          <div className="film-layer film-cut-layer">
            <div className="film-cut" />
          </div>
          <div className="film-layer film-trail-layer">
            <div className="film-trail-mask">
              <img alt="" className="film-trail" src={slashTrail} />
            </div>
          </div>
          <div className="film-layer film-sickle-layer">
            <img alt="" className="film-sickle" src={symbolOnDarkNoDot} />
          </div>
          <div className="film-layer film-verdict-layer">
            {pulseFrames.map((pulseFrame) => (
              <img
                alt=""
                className="film-pulse"
                key={pulseFrame}
                src={pulseFrame}
              />
            ))}
            <img alt="" className="film-big-light" src={semaphoreFalse} />
            <div className="film-big-word">
              {["F", "A", "L", "S"].map((letter) => (
                <span className="film-big-letter" key={letter}>
                  {letter}
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
