import {
  CircleExclamationPoint,
  MonitorUp,
  PictureInPicture2,
  Square,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import halftoneCornerUrl from "../../Brand/graphics/svg/falc-halftone-corner.svg";
import symbolOnDarkUrl from "../../Brand/logo/symbol/svg/falc-symbol-on-dark.svg";
import symbolOnDarkNoDotUrl from "../../Brand/logo/symbol/svg/falc-symbol-on-dark-nodot.svg";
import {
  buildLiveWebSocketUrl,
  encodeLiveBinaryFrame,
  type LiveDisplayMessage,
  parseLiveDisplayMessage,
} from "./api";
import { BubbleDemo } from "./BubbleDemo";
import { PageHeader } from "./PageHeader";
import {
  FalcPill,
  pixelLightUrl,
  semaphoreUrl,
  VerdictBanner,
  VerdictChip,
  verdictTitle,
  verdictVideoColor,
} from "./Verdict";

type CaptureStatus = "idle" | "connecting" | "live" | "error";

type SessionVerdict = {
  id: string;
  verdict: "green" | "amber" | "red";
  claim: string;
  reason: string;
  sourceApp: string;
};

function renderPopupWindow(
  popup: Window,
  display: LiveDisplayMessage,
  captureStatus: CaptureStatus,
) {
  const doc = popup.document;
  doc.title = "Falç · En directe";
  doc.body.style.margin = "0";
  doc.body.style.padding = "16px";
  doc.body.style.fontFamily = "'Aribau Grotesk', system-ui, sans-serif";
  doc.body.style.background = "#141414";
  doc.body.style.color = "#FFFFFF";
  doc.body.replaceChildren();

  const header = doc.createElement("div");
  header.style.display = "flex";
  header.style.justifyContent = "space-between";
  header.style.alignItems = "center";
  header.style.marginBottom = "12px";
  const brand = doc.createElement("span");
  brand.style.display = "inline-flex";
  brand.style.alignItems = "center";
  brand.style.gap = "8px";
  brand.style.borderRadius = "999px";
  brand.style.background = "rgb(255 255 255 / 0.08)";
  brand.style.padding = "6px 12px 6px 10px";
  const symbol = doc.createElement("img");
  symbol.src = new URL(symbolOnDarkNoDotUrl, window.location.href).href;
  symbol.alt = "";
  symbol.style.height = "17px";
  const name = doc.createElement("strong");
  name.textContent = "falç";
  name.style.fontFamily = "Ciutadella, system-ui, sans-serif";
  name.style.fontSize = "13px";
  const light = doc.createElement("img");
  light.src = new URL(
    pixelLightUrl[display.state === "verdict" ? display.verdict : "listening"],
    window.location.href,
  ).href;
  light.alt = "";
  light.style.width = "12px";
  light.style.height = "12px";
  brand.append(symbol, name, light);
  const appTag = doc.createElement("span");
  appTag.textContent =
    display.source_app || statusBadgeText(captureStatus, display);
  appTag.style.fontSize = "11px";
  appTag.style.color = "rgb(255 255 255 / 0.6)";
  header.append(brand, appTag);
  doc.body.append(header);

  const card = doc.createElement("div");
  card.style.borderRadius = "16px";
  card.style.padding = "12px 14px";
  card.style.background = "rgb(255 255 255 / 0.06)";

  if (display.state === "verdict") {
    card.style.outline = `2px solid ${verdictVideoColor[display.verdict]}`;
    card.style.outlineOffset = "-1px";

    const title = doc.createElement("p");
    title.textContent = verdictTitle[display.verdict];
    title.style.color = verdictVideoColor[display.verdict];
    title.style.fontWeight = "700";
    title.style.fontSize = "14px";
    title.style.margin = "0";

    const claim = doc.createElement("p");
    claim.textContent = display.claim;
    claim.style.fontWeight = "700";
    claim.style.fontSize = "15px";
    claim.style.lineHeight = "1.4";
    claim.style.margin = "8px 0 4px";

    const reason = doc.createElement("p");
    reason.textContent = display.reason;
    reason.style.fontSize = "12.5px";
    reason.style.lineHeight = "1.45";
    reason.style.margin = "0";
    reason.style.color = "rgb(255 255 255 / 0.85)";

    card.append(title, claim, reason);
  } else {
    const info = doc.createElement("p");
    info.textContent =
      display.state === "listening"
        ? `Escoltant ${display.source_app || "la pantalla"}…`
        : "En repòs · obre una notícia, tuit o vídeo.";
    info.style.fontSize = "13px";
    info.style.fontWeight = "700";
    info.style.margin = "0";
    card.append(info);

    if (display.detected_text) {
      const preview = doc.createElement("p");
      preview.textContent = display.detected_text;
      preview.style.fontSize = "12px";
      preview.style.lineHeight = "1.45";
      preview.style.color = "rgb(255 255 255 / 0.7)";
      preview.style.margin = "8px 0 0";
      card.append(preview);
    }
  }
  doc.body.append(card);
}

const SCREENSHOT_INTERVAL_MS = 2000;
const SCREENSHOT_TARGET_WIDTH = 1024;
const SCREENSHOT_QUALITY = 0.75;
const TARGET_SAMPLE_RATE = 16000;
const PCM_CHUNK_SAMPLES = 3200;
const STALE_TIMEOUT_MS = 5000;

function downsampleToPcm16(
  input: Float32Array,
  inputSampleRate: number,
): Int16Array {
  if (inputSampleRate === TARGET_SAMPLE_RATE) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i += 1) {
      const sample = Math.max(-1, Math.min(1, input[i] ?? 0));
      out[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
    }
    return out;
  }
  const ratio = inputSampleRate / TARGET_SAMPLE_RATE;
  const outputLength = Math.floor(input.length / ratio);
  const out = new Int16Array(outputLength);
  for (let i = 0; i < outputLength; i += 1) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    let count = 0;
    for (let j = start; j < end; j += 1) {
      sum += input[j] ?? 0;
      count += 1;
    }
    const average = count > 0 ? sum / count : 0;
    const clamped = Math.max(-1, Math.min(1, average));
    out[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
  }
  return out;
}

function surfaceLabel(kind: string | undefined): string {
  if (kind === "reel") return "Vídeo curt / Reel";
  if (kind === "feed") return "Feed / Notícies";
  if (kind === "story") return "Story";
  if (kind === "messages") return "Missatges (privat)";
  return "Pantalla";
}

function statusBadgeText(
  captureStatus: CaptureStatus,
  display: LiveDisplayMessage,
): string {
  if (captureStatus === "connecting") return "Connectant…";
  if (captureStatus !== "live") return "Inactiu";
  if (display.state === "listening") return "Analitzant en directe…";
  if (display.state === "verdict") return "Veredicte actiu";
  return "En espera (sense afirmacions)";
}

export function LiveWidget({ accessToken }: { accessToken: string }) {
  const [mode, setMode] = useState<"pc" | "demo">("pc");
  const [captureStatus, setCaptureStatus] = useState<CaptureStatus>("idle");
  const [errorMessage, setErrorMessage] = useState("");
  const [display, setDisplay] = useState<LiveDisplayMessage>({
    type: "display",
    state: "hidden",
  });
  const [sessionVerdicts, setSessionVerdicts] = useState<SessionVerdict[]>([]);
  const [hasTabAudio, setHasTabAudio] = useState(false);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const popupRef = useRef<Window | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const socketRef = useRef<WebSocket | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const frameTimerRef = useRef<number | null>(null);
  const staleTimerRef = useRef<number | null>(null);
  const startedAtRef = useRef<number>(0);

  const stopCapture = useCallback(() => {
    if (frameTimerRef.current !== null) {
      window.clearInterval(frameTimerRef.current);
      frameTimerRef.current = null;
    }
    if (staleTimerRef.current !== null) {
      window.clearTimeout(staleTimerRef.current);
      staleTimerRef.current = null;
    }
    if (socketRef.current) {
      socketRef.current.close();
      socketRef.current = null;
    }
    if (audioContextRef.current) {
      void audioContextRef.current.close();
      audioContextRef.current = null;
    }
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setHasTabAudio(false);
    setCaptureStatus("idle");
    setDisplay({ type: "display", state: "hidden" });
  }, []);

  useEffect(() => {
    const popup = popupRef.current;
    if (popup && !popup.closed) {
      renderPopupWindow(popup, display, captureStatus);
    }
  }, [display, captureStatus]);

  function openFloatingWindow() {
    const popup = window.open(
      "",
      "falc-live-widget",
      "popup,width=380,height=300",
    );
    if (popup) {
      popupRef.current = popup;
      renderPopupWindow(popup, display, captureStatus);
    }
  }

  useEffect(() => {
    return () => {
      stopCapture();
      if (popupRef.current && !popupRef.current.closed) {
        popupRef.current.close();
      }
    };
  }, [stopCapture]);

  async function startCapture() {
    setErrorMessage("");
    if (!navigator.mediaDevices?.getDisplayMedia) {
      setErrorMessage(
        "Aquest navegador no suporta captura de pantalla. Prova Chrome o Edge a l'ordinador.",
      );
      setCaptureStatus("error");
      return;
    }

    setCaptureStatus("connecting");
    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({
        video: { width: { ideal: 1280 }, frameRate: { ideal: 5 } },
        audio: true,
      });
      streamRef.current = stream;

      const videoTrack = stream.getVideoTracks()[0];
      if (videoTrack) {
        videoTrack.onended = () => {
          stopCapture();
        };
      }
      const audioTracks = stream.getAudioTracks();
      setHasTabAudio(audioTracks.length > 0);

      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }

      const socket = new WebSocket(buildLiveWebSocketUrl());
      socketRef.current = socket;
      startedAtRef.current = Date.now();

      const resetStaleWatchdog = () => {
        if (staleTimerRef.current !== null) {
          window.clearTimeout(staleTimerRef.current);
        }
        staleTimerRef.current = window.setTimeout(() => {
          setDisplay((previous) => ({
            type: "display",
            state: "hidden",
            source_app: previous.source_app,
            screen_kind: previous.screen_kind,
          }));
        }, STALE_TIMEOUT_MS);
      };

      socket.onopen = () => {
        socket.send(
          JSON.stringify({
            type: "hello",
            protocol: 1,
            platform: "web",
            mode: "auto",
            access_token: accessToken,
          }),
        );
        setCaptureStatus("live");
        resetStaleWatchdog();

        const canvas = document.createElement("canvas");
        const captureFrame = () => {
          const video = videoRef.current;
          if (
            !video ||
            video.videoWidth === 0 ||
            video.videoHeight === 0 ||
            socket.readyState !== WebSocket.OPEN
          ) {
            return;
          }
          const scale = Math.min(1, SCREENSHOT_TARGET_WIDTH / video.videoWidth);
          canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
          canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
          const context = canvas.getContext("2d");
          if (!context) return;
          context.drawImage(video, 0, 0, canvas.width, canvas.height);
          canvas.toBlob(
            (blob) => {
              if (!blob || socket.readyState !== WebSocket.OPEN) return;
              void blob.arrayBuffer().then((buffer) => {
                if (socket.readyState !== WebSocket.OPEN) return;
                const frame = encodeLiveBinaryFrame(
                  2,
                  Date.now() - startedAtRef.current,
                  new Uint8Array(buffer),
                );
                socket.send(frame);
              });
            },
            "image/jpeg",
            SCREENSHOT_QUALITY,
          );
        };

        captureFrame();
        frameTimerRef.current = window.setInterval(
          captureFrame,
          SCREENSHOT_INTERVAL_MS,
        );

        if (audioTracks.length > 0) {
          const audioStream = new MediaStream(audioTracks);
          const audioContext = new AudioContext();
          audioContextRef.current = audioContext;
          const source = audioContext.createMediaStreamSource(audioStream);
          const processor = audioContext.createScriptProcessor(4096, 1, 1);
          const pendingSamples: number[] = [];

          processor.onaudioprocess = (event) => {
            if (socket.readyState !== WebSocket.OPEN) return;
            const channel = event.inputBuffer.getChannelData(0);
            const pcm = downsampleToPcm16(channel, audioContext.sampleRate);
            for (let i = 0; i < pcm.length; i += 1) {
              pendingSamples.push(pcm[i] ?? 0);
            }
            while (pendingSamples.length >= PCM_CHUNK_SAMPLES) {
              const chunk = new Int16Array(
                pendingSamples.splice(0, PCM_CHUNK_SAMPLES),
              );
              const bytes = new Uint8Array(
                chunk.buffer,
                chunk.byteOffset,
                chunk.byteLength,
              );
              const frame = encodeLiveBinaryFrame(
                1,
                Date.now() - startedAtRef.current,
                bytes,
              );
              socket.send(frame);
            }
          };

          source.connect(processor);
          processor.connect(audioContext.destination);
        }
      };

      socket.onmessage = (event) => {
        if (typeof event.data !== "string") return;
        try {
          const parsed = parseLiveDisplayMessage(event.data);
          setDisplay(parsed);
          if (parsed.state === "verdict") {
            setSessionVerdicts((previous) => {
              if (previous.some((item) => item.claim === parsed.claim)) {
                return previous;
              }
              return [
                {
                  id: `${Date.now()}-${parsed.claim.slice(0, 24)}`,
                  verdict: parsed.verdict,
                  claim: parsed.claim,
                  reason: parsed.reason,
                  sourceApp: parsed.source_app || "Pantalla",
                },
                ...previous,
              ].slice(0, 10);
            });
          }
          resetStaleWatchdog();
        } catch {
          setErrorMessage("Resposta inesperada del servidor en directe.");
        }
      };

      socket.onerror = () => {
        setErrorMessage("Error de connexió amb /v1/live.");
        setCaptureStatus("error");
      };

      socket.onclose = () => {
        if (socketRef.current === socket) {
          stopCapture();
        }
      };
    } catch {
      stopCapture();
      setErrorMessage(
        "No s'ha iniciat la captura de pantalla (permís cancel·lat o no disponible).",
      );
      setCaptureStatus("error");
    }
  }

  const lightState =
    display.state === "verdict" ? display.verdict : "listening";

  return (
    <section aria-labelledby="live-widget-heading" className="space-y-10">
      <PageHeader
        description="Comparteix una pestanya de Twitter/X, 3Cat, YouTube o Reels. Falç detecta quina app mires, filtra converses privades o bromes i mostra el veredicte només quan hi ha una afirmació verificable."
        eyebrow="Widget en directe · PC i navegador"
        title="Un semàfor sobre la teva pantalla."
        titleId="live-widget-heading"
      >
        <fieldset aria-label="Mode del widget" className="segmented">
          <button
            aria-pressed={mode === "pc"}
            onClick={() => setMode("pc")}
            type="button"
          >
            Pantalla real (PC)
          </button>
          <button
            aria-pressed={mode === "demo"}
            onClick={() => {
              stopCapture();
              setMode("demo");
            }}
            type="button"
          >
            Demo mòbil
          </button>
        </fieldset>
      </PageHeader>

      {mode === "demo" ? (
        <BubbleDemo />
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div className="card-large space-y-4 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-2 rounded-full border border-line bg-paper-2 px-3 py-1.5 text-xs font-medium">
                  <span
                    aria-hidden="true"
                    className={`size-2 rounded-full ${
                      captureStatus === "live"
                        ? "pixel-pulse bg-ampolla-2"
                        : "bg-grey/50"
                    }`}
                  />
                  {statusBadgeText(captureStatus, display)}
                </span>
                {display.source_app && (
                  <span className="rounded-full border border-line px-3 py-1.5 text-xs text-grey">
                    {display.source_app} · {surfaceLabel(display.screen_kind)}
                  </span>
                )}
                {captureStatus === "live" && (
                  <span className="rounded-full border border-line px-3 py-1.5 text-xs text-grey">
                    {hasTabAudio ? "Àudio + pantalla" : "Només pantalla"}
                  </span>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                {captureStatus === "live" && (
                  <button
                    className="button-secondary"
                    onClick={openFloatingWindow}
                    type="button"
                  >
                    <PictureInPicture2 aria-hidden="true" className="size-4" />
                    Finestra flotant
                  </button>
                )}
                {captureStatus === "live" || captureStatus === "connecting" ? (
                  <button
                    className="button-dark"
                    onClick={stopCapture}
                    type="button"
                  >
                    <Square aria-hidden="true" className="size-4" />
                    Atura captura
                  </button>
                ) : (
                  <button
                    className="button-primary"
                    onClick={() => void startCapture()}
                    type="button"
                  >
                    <MonitorUp aria-hidden="true" className="size-4" />
                    Comparteix pantalla o pestanya
                  </button>
                )}
              </div>
            </div>

            {errorMessage && (
              <p
                className="card flex items-center gap-3 p-4 text-sm"
                role="alert"
              >
                <CircleExclamationPoint
                  aria-hidden="true"
                  className="size-5 shrink-0 text-fusta-dark"
                />
                {errorMessage}
              </p>
            )}

            <div className="relative aspect-[16/10] w-full overflow-hidden rounded-card bg-ink">
              <video
                aria-label="Previsualització de pantalla compartida"
                className="size-full object-contain"
                muted
                playsInline
                ref={videoRef}
              />
              {captureStatus !== "live" && (
                <div className="absolute inset-0 flex flex-col items-start justify-end overflow-hidden bg-ampolla p-6 sm:p-8">
                  <img
                    alt=""
                    className="pointer-events-none absolute -top-16 -right-16 w-80 max-w-[70%] sm:w-[420px]"
                    src={halftoneCornerUrl}
                  />
                  <img
                    alt=""
                    className="relative mb-auto h-12 w-auto"
                    src={symbolOnDarkUrl}
                  />
                  <p className="relative max-w-md font-display text-[19px]/[24px] font-bold tracking-[-0.4px] text-white sm:text-[22px]/[26px]">
                    Comparteix una pestanya amb notícies, X/Twitter o un vídeo.
                  </p>
                  <p className="relative mt-2 max-w-md text-sm text-white/70">
                    Marca &ldquo;Comparteix també l'àudio de la pestanya&rdquo;
                    si mires vídeos (YouTube, 3Cat, Reels). Els fotogrames i
                    l'àudio només viuen a la memòria.
                  </p>
                </div>
              )}
              {captureStatus === "live" && (
                <>
                  <div className="absolute top-3 left-3">
                    <FalcPill isOpen={false} state={lightState} />
                  </div>
                  {display.state === "verdict" && (
                    <div className="absolute inset-x-3 bottom-3 mx-auto max-w-md space-y-3 sm:inset-x-6 sm:bottom-6">
                      <p className="claim-caption text-center text-base/snug sm:text-lg/snug">
                        {display.claim}
                      </p>
                      <VerdictBanner
                        text={display.reason}
                        verdict={display.verdict}
                      />
                    </div>
                  )}
                </>
              )}
            </div>
          </div>

          <aside className="space-y-4">
            <div className="card space-y-3 p-5">
              <div className="flex items-center justify-between gap-2">
                <p className="label text-grey">Semàfor actiu</p>
                <span className="rounded-full bg-ink px-2.5 py-1.5">
                  <img
                    alt=""
                    className={`h-3 ${display.state === "hidden" ? "opacity-50" : ""}`}
                    src={semaphoreUrl[lightState]}
                  />
                </span>
              </div>
              {display.state === "verdict" ? (
                <div className="space-y-2.5">
                  <VerdictChip verdict={display.verdict} />
                  <p className="text-[15px]/[22px] font-bold">
                    {display.claim}
                  </p>
                  <p className="text-[14px]/[20px] text-grey">
                    {display.reason}
                  </p>
                </div>
              ) : display.state === "listening" ? (
                <div className="space-y-2">
                  <p className="text-[14px] font-bold">
                    Escoltant {display.source_app || "el contingut visible"}…
                  </p>
                  <p className="text-[13px]/[19px] text-grey">
                    <code>catdecide-1</code> filtra bromes o opinió i només
                    activa el veredicte si detecta una afirmació comprovable.
                  </p>
                  {display.detected_text && (
                    <p className="rounded-xl bg-paper p-3 text-[13px]/[19px]">
                      <strong className="label mb-1 block text-grey">
                        Text detectat
                      </strong>
                      {display.detected_text}
                    </p>
                  )}
                </div>
              ) : (
                <div className="space-y-2">
                  <p className="text-[14px] font-bold">En repòs</p>
                  <p className="text-[13px]/[19px] text-grey">
                    Quan obris X/Twitter, 3Cat, YouTube o Reels, el widget
                    identificarà l'app automàticament. Els xats privats
                    (Missatges) sempre s'ignoren.
                  </p>
                </div>
              )}
            </div>

            {sessionVerdicts.length > 0 && (
              <div className="card space-y-3 p-5">
                <p className="label text-grey">
                  Verificacions d'aquesta sessió
                </p>
                <ul className="space-y-2">
                  {sessionVerdicts.map((item) => (
                    <li className="rounded-xl bg-paper p-3" key={item.id}>
                      <div className="flex items-center justify-between gap-2">
                        <VerdictChip verdict={item.verdict} />
                        <span className="text-xs text-grey">
                          {item.sourceApp}
                        </span>
                      </div>
                      <p className="mt-2 text-sm font-medium">{item.claim}</p>
                      <p className="mt-1 text-[13px]/[18px] text-grey">
                        {item.reason}
                      </p>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="space-y-2 rounded-card bg-paper-2 p-5 text-[13px]/[19px] text-grey">
              <p className="label text-ink">
                Mateix protocol que iOS i Android
              </p>
              <p>
                Aquest widget usa <code>/v1/live</code> (captures JPEG + PCM 16
                kHz) amb Gemini 2.5 Flash per entendre l'app en pantalla,
                Whisper-ca + <code>catdecide-1</code> per filtrar i OpenAI +
                3Cat RSS per verificar.
              </p>
            </div>
          </aside>
        </div>
      )}
    </section>
  );
}
