import { useCallback, useEffect, useRef, useState } from "react";
import {
  buildLiveWebSocketUrl,
  encodeLiveBinaryFrame,
  type LiveDisplayMessage,
  parseLiveDisplayMessage,
} from "./api";
import { BubbleDemo } from "./BubbleDemo";
import { VerdictTag } from "./VerdictTag";

type CaptureStatus = "idle" | "connecting" | "live" | "error";

type SessionVerdict = {
  id: string;
  verdict: "green" | "amber" | "red";
  claim: string;
  reason: string;
  sourceApp: string;
};

const VERDICT_COLORS: Record<"green" | "amber" | "red", string> = {
  green: "#12613f",
  amber: "#714800",
  red: "#9c2929",
};

const VERDICT_BG: Record<"green" | "amber" | "red", string> = {
  green: "#d9f7e5",
  amber: "#ffedbf",
  red: "#ffe0db",
};

const VERDICT_TITLES: Record<"green" | "amber" | "red", string> = {
  green: "Confirmat",
  amber: "No clar",
  red: "Contradit",
};

function renderPopupWindow(
  popup: Window,
  display: LiveDisplayMessage,
  captureStatus: CaptureStatus,
) {
  const doc = popup.document;
  doc.title = "Àmbar · Semàfor en directe";
  doc.body.style.margin = "0";
  doc.body.style.padding = "14px";
  doc.body.style.fontFamily =
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
  doc.body.style.background = "#faf8f2";
  doc.body.style.color = "#0f172a";
  doc.body.replaceChildren();

  const header = doc.createElement("div");
  header.style.display = "flex";
  header.style.justifyContent = "space-between";
  header.style.alignItems = "center";
  header.style.marginBottom = "10px";
  const brand = doc.createElement("strong");
  brand.textContent = "Àmbar · En directe";
  brand.style.fontSize = "13px";
  const appTag = doc.createElement("span");
  appTag.textContent =
    display.source_app || statusBadgeText(captureStatus, display);
  appTag.style.fontSize = "11px";
  appTag.style.color = "#475569";
  header.append(brand, appTag);
  doc.body.append(header);

  if (display.state === "verdict") {
    const pill = doc.createElement("div");
    pill.textContent = VERDICT_TITLES[display.verdict];
    pill.style.display = "inline-block";
    pill.style.padding = "4px 10px";
    pill.style.borderRadius = "999px";
    pill.style.fontWeight = "800";
    pill.style.fontSize = "12px";
    pill.style.color = VERDICT_COLORS[display.verdict];
    pill.style.background = VERDICT_BG[display.verdict];

    const claim = doc.createElement("p");
    claim.textContent = display.claim;
    claim.style.fontWeight = "800";
    claim.style.fontSize = "14px";
    claim.style.margin = "10px 0 6px";

    const reason = doc.createElement("p");
    reason.textContent = display.reason;
    reason.style.fontSize = "13px";
    reason.style.lineHeight = "1.45";
    reason.style.margin = "0";
    reason.style.color = "#334155";

    doc.body.append(pill, claim, reason);
  } else {
    const info = doc.createElement("p");
    info.textContent =
      display.state === "listening"
        ? `Analitzant ${display.source_app || "la pantalla"}…`
        : "En repòs · obre una notícia, tuit o vídeo.";
    info.style.fontSize = "13px";
    info.style.fontWeight = "700";
    info.style.margin = "6px 0";
    doc.body.append(info);

    if (display.detected_text) {
      const preview = doc.createElement("p");
      preview.textContent = display.detected_text;
      preview.style.fontSize = "12px";
      preview.style.color = "#475569";
      preview.style.background = "#efeae0";
      preview.style.padding = "8px";
      preview.style.borderRadius = "8px";
      doc.body.append(preview);
    }
  }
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
      "ambar-live-widget",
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

  return (
    <section aria-labelledby="live-widget-heading" className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Widget en directe · PC i navegador</p>
          <h1 id="live-widget-heading" className="screen-title">
            Un semàfor sobre la teva pantalla.
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-700">
            Comparteix una pestanya de Twitter/X, 3Cat, YouTube o Reels. Àmbar
            detecta quina app mires, filtra converses privades o bromes i mostra
            el veredicte només quan hi ha una afirmació verificable.
          </p>
        </div>
        <fieldset aria-label="Mode del widget" className="pill-toggle">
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
      </div>

      {mode === "demo" ? (
        <div className="max-w-md">
          <BubbleDemo />
        </div>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[1.35fr_1fr]">
          <div className="editor-card space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className="status-chip"
                  data-live={captureStatus === "live" ? "true" : "false"}
                >
                  <span aria-hidden="true" className="status-dot" />
                  {statusBadgeText(captureStatus, display)}
                </span>
                {display.source_app && (
                  <span className="meta-chip">
                    {display.source_app} · {surfaceLabel(display.screen_kind)}
                  </span>
                )}
                {captureStatus === "live" && (
                  <span className="meta-chip">
                    {hasTabAudio ? "Àudio + pantalla" : "Només pantalla"}
                  </span>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                {captureStatus === "live" && (
                  <button
                    className="secondary-button"
                    onClick={openFloatingWindow}
                    type="button"
                  >
                    Finestra flotant
                  </button>
                )}
                {captureStatus === "live" || captureStatus === "connecting" ? (
                  <button
                    className="secondary-button"
                    onClick={stopCapture}
                    type="button"
                  >
                    Atura captura
                  </button>
                ) : (
                  <button
                    className="primary-button"
                    onClick={() => void startCapture()}
                    type="button"
                  >
                    Comparteix pantalla o pestanya
                  </button>
                )}
              </div>
            </div>

            {errorMessage && (
              <p
                className="rounded-xl bg-red-50 p-3 text-sm font-semibold text-red-800"
                role="alert"
              >
                {errorMessage}
              </p>
            )}

            <div className="live-stage">
              <video
                aria-label="Previsualització de pantalla compartida"
                className="live-video"
                muted
                playsInline
                ref={videoRef}
              />
              {captureStatus !== "live" && (
                <div className="live-placeholder">
                  <p className="text-base font-black text-slate-900">
                    Comparteix una pestanya amb notícies, X/Twitter o un vídeo
                  </p>
                  <p className="mt-1 max-w-sm text-xs text-slate-600">
                    Marca &ldquo;Comparteix també l'àudio de la pestanya&rdquo;
                    si mires vídeos (YouTube, 3Cat, Reels). Els fotogrames i
                    l'àudio només viuen a la memòria.
                  </p>
                </div>
              )}
              {captureStatus === "live" && display.state === "verdict" && (
                <div
                  className="floating-overlay"
                  data-verdict={display.verdict}
                >
                  <VerdictTag verdict={display.verdict} />
                  <p className="mt-1.5 text-sm font-bold leading-snug text-slate-950">
                    {display.claim}
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-700">
                    {display.reason}
                  </p>
                </div>
              )}
            </div>
          </div>

          <aside className="space-y-4">
            <div className="editor-card space-y-3">
              <p className="eyebrow mb-0">Semàfor actiu</p>
              {display.state === "verdict" ? (
                <div className="space-y-2.5">
                  <VerdictTag verdict={display.verdict} />
                  <p className="text-base font-black leading-snug text-slate-950">
                    {display.claim}
                  </p>
                  <p className="text-sm leading-relaxed text-slate-700">
                    {display.reason}
                  </p>
                </div>
              ) : display.state === "listening" ? (
                <div className="space-y-1.5">
                  <p className="text-sm font-bold text-slate-900">
                    Escoltant i analitzant{" "}
                    {display.source_app || "el contingut visible"}…
                  </p>
                  <p className="text-xs leading-relaxed text-slate-600">
                    `catdecide-1` filtra bromes o opinió i només activa el
                    veredicte si detecta una afirmació comprovable.
                  </p>
                  {display.detected_text && (
                    <p className="rounded-xl bg-stone-100 p-2.5 text-xs text-slate-700">
                      <strong className="block text-[11px] text-slate-500 uppercase">
                        Text detectat
                      </strong>
                      {display.detected_text}
                    </p>
                  )}
                </div>
              ) : (
                <div className="space-y-1.5">
                  <p className="text-sm font-bold text-slate-900">
                    Bombolla en repòs
                  </p>
                  <p className="text-xs leading-relaxed text-slate-600">
                    Quan obris X/Twitter, 3Cat, YouTube o Reels, el widget
                    identificarà l'app automàticament. Els xats privats
                    (`Missatges`) sempre s'ignoren.
                  </p>
                </div>
              )}
            </div>

            {sessionVerdicts.length > 0 && (
              <div className="editor-card space-y-2.5">
                <p className="eyebrow mb-0">Verificacions d'aquesta sessió</p>
                {sessionVerdicts.map((item) => (
                  <div
                    className="rounded-xl border border-stone-200 bg-[#faf8f2] p-3"
                    key={item.id}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <VerdictTag verdict={item.verdict} />
                      <span className="text-[11px] font-semibold text-slate-500">
                        {item.sourceApp}
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs font-bold text-slate-900">
                      {item.claim}
                    </p>
                    <p className="mt-1 text-xs leading-relaxed text-slate-600">
                      {item.reason}
                    </p>
                  </div>
                ))}
              </div>
            )}

            <div className="editor-card space-y-2 text-xs leading-relaxed text-slate-600">
              <p className="font-extrabold tracking-wide text-slate-900 uppercase">
                Mateix protocol que iOS i Android
              </p>
              <p>
                Aquest widget usa <code>/v1/live</code> (1 fps JPEG 400 px + PCM
                16 kHz) amb Gemini 2.5 Flash per entendre l'app en pantalla,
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
