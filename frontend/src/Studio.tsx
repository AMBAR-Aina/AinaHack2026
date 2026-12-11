import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronDown,
  ChevronRight,
  CircleExclamationPoint,
  ExternalLink,
  type LucideIcon,
  Mic,
  Newspaper,
  Rss,
  ScanSearch,
  Square,
  Type,
  Upload,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import dotWaveformUrl from "../../Brand/graphics/svg/falc-dot-waveform.svg";
import {
  createAudioFactCheck,
  createFactCheck,
  type EngineKind,
  type FactCheck,
  fetchLiveNews,
  fetchRecentFactChecks,
  type StoredFactCheck,
} from "./api";
import { PageHeader } from "./PageHeader";
import { VerdictChip } from "./Verdict";

type StudioInput = { text: string } | { media: Blob };
type RecordingStatus = "idle" | "requesting" | "recording" | "stopping";

const engineLabel: Record<EngineKind, string> = {
  openai: "OpenAI + 3Cat RSS",
  bsc: "BSC AINA",
};

const sourceKind: Record<
  StoredFactCheck["source_kind"],
  { label: string; Icon: LucideIcon }
> = {
  text: { label: "Text", Icon: Type },
  audio: { label: "Àudio", Icon: Mic },
  rss: { label: "Notícia", Icon: Rss },
};

function stopMicrophone(stream: MediaStream) {
  for (const track of stream.getTracks()) {
    track.stop();
  }
}

function SourceRowContent({
  Icon,
  title,
  detail,
  TrailingIcon,
}: {
  Icon: LucideIcon;
  title: string;
  detail: string;
  TrailingIcon: LucideIcon;
}) {
  return (
    <>
      <Icon aria-hidden="true" className="size-[18px] shrink-0 text-ampolla" />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{title}</span>
        <span className="block truncate text-xs text-grey">{detail}</span>
      </span>
      <TrailingIcon aria-hidden="true" className="size-4 shrink-0 text-grey" />
    </>
  );
}

function ClaimCard({ claim }: { claim: FactCheck["claims"][number] }) {
  return (
    <details className="group card" open>
      <summary className="flex list-none items-start gap-4 p-5 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1 space-y-3">
          <VerdictChip verdict={claim.verdict} />
          <span className="block text-[16px]/[24px] font-bold">
            {claim.text}
          </span>
        </span>
        <ChevronDown
          aria-hidden="true"
          className="mt-0.5 size-5 shrink-0 text-grey transition-transform group-open:rotate-180"
        />
      </summary>
      <div className="space-y-4 border-t border-line px-5 pt-4 pb-5 text-[15px]/[22px]">
        <p>{claim.reason}</p>
        {claim.suggested_rewrite && (
          <div className="rounded-[14px] bg-salvia/60 p-4">
            <p className="label text-ampolla">Correcció suggerida</p>
            <p className="mt-2">{claim.suggested_rewrite}</p>
          </div>
        )}
        {claim.sources.length > 0 && (
          <div>
            <p className="label text-grey">Fonts</p>
            <ul className="mt-2 space-y-2">
              {claim.sources.map((source) => (
                <li key={source.url}>
                  <a
                    className="source-row"
                    href={source.url}
                    rel="noreferrer"
                    target="_blank"
                  >
                    <SourceRowContent
                      detail={new URL(source.url).hostname.replace(
                        /^www\./,
                        "",
                      )}
                      Icon={Newspaper}
                      title={source.title}
                      TrailingIcon={ExternalLink}
                    />
                  </a>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </details>
  );
}

function HistoryItem({
  check,
  onSelect,
}: {
  check: StoredFactCheck;
  onSelect: (text: string) => void;
}) {
  const firstClaim = check.claims[0];
  const { label, Icon } = sourceKind[check.source_kind];
  return (
    <button
      className="card w-full p-3.5 text-left transition-colors hover:border-grey"
      onClick={() => onSelect(check.input_text)}
      type="button"
    >
      <span className="flex items-center justify-between gap-2">
        {firstClaim ? (
          <VerdictChip verdict={firstClaim.verdict} />
        ) : (
          <span className="label rounded-chip bg-paper-2 px-2.5 py-[5px] text-grey">
            Sense afirmacions
          </span>
        )}
        <span className="inline-flex items-center gap-1 text-xs text-grey">
          <Icon aria-hidden="true" className="size-3.5" />
          {label}
        </span>
      </span>
      <span className="mt-2.5 line-clamp-2 block text-sm font-medium">
        {check.input_text}
      </span>
      {firstClaim && (
        <span className="mt-1 line-clamp-2 block text-[13px]/[18px] text-grey">
          {firstClaim.reason}
        </span>
      )}
    </button>
  );
}

function useRecording(submit: (input: StudioInput) => void) {
  const [status, setStatus] = useState<RecordingStatus>("idle");
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const microphone = useRef<MediaStream | null>(null);
  const request = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      request.current?.abort();
      if (microphone.current) stopMicrophone(microphone.current);
    };
  }, []);

  async function startRecording() {
    const recordingRequest = new AbortController();
    request.current = recordingRequest;
    setError("");
    setStatus("requesting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (recordingRequest.signal.aborted) {
        stopMicrophone(stream);
        return;
      }
      microphone.current = stream;
      const activeRecorder = new MediaRecorder(stream);
      recorder.current = activeRecorder;
      const chunks: Blob[] = [];
      activeRecorder.ondataavailable = (event) => chunks.push(event.data);
      activeRecorder.onerror = () => {
        if (!recordingRequest.signal.aborted) {
          recordingRequest.abort();
          stopMicrophone(stream);
          setStatus("idle");
          setError("No s'ha pogut enregistrar l'àudio.");
        }
      };
      activeRecorder.onstop = () => {
        stopMicrophone(stream);
        if (!recordingRequest.signal.aborted) {
          recorder.current = null;
          microphone.current = null;
          setStatus("idle");
          const audio = new Blob(chunks, { type: activeRecorder.mimeType });
          if (audio.size > 0) {
            submit({ media: audio });
          } else {
            setError("No s'ha enregistrat cap àudio.");
          }
        }
      };
      activeRecorder.start();
      setStatus("recording");
    } catch {
      if (microphone.current) stopMicrophone(microphone.current);
      if (!recordingRequest.signal.aborted) {
        setStatus("idle");
        setError("No s'ha pogut accedir al micròfon.");
      }
    }
  }

  function stopRecording() {
    setStatus("stopping");
    recorder.current?.stop();
  }

  return { error, status, startRecording, stopRecording };
}

export function Studio({
  accessToken,
  isAdmin,
}: {
  accessToken: string;
  isAdmin: boolean;
}) {
  const [script, setScript] = useState("");
  const [engine, setEngine] = useState<EngineKind>("openai");
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const queryClient = useQueryClient();

  const newsQuery = useQuery({
    queryKey: ["live-news"],
    queryFn: fetchLiveNews,
    staleTime: 60_000,
  });

  const historyQuery = useQuery({
    queryKey: ["fact-checks"],
    queryFn: () => fetchRecentFactChecks(accessToken, 10),
    refetchInterval: 10_000,
  });

  const factCheck = useMutation({
    mutationFn: (input: StudioInput) =>
      "text" in input
        ? createFactCheck(input.text, accessToken, { engine })
        : createAudioFactCheck(input.media, accessToken, {
            engine,
            stt: engine === "bsc" ? "bsc-ca" : "elevenlabs",
          }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["fact-checks"] });
    },
  });

  const recording = useRecording(factCheck.mutate);

  return (
    <section aria-labelledby="studio-heading" className="space-y-10">
      <PageHeader
        description="Enganxa un text, enregistra àudio o puja un clip curt en català (o qualsevol idioma) per revisar afirmacions abans de publicar."
        eyebrow="Per a creadors"
        title="Comprova el teu guió."
        titleId="studio-heading"
      >
        <fieldset aria-label="Motor de verificació" className="segmented">
          {(["openai", "bsc"] as const).map((kind) => (
            <button
              aria-pressed={engine === kind}
              key={kind}
              onClick={() => setEngine(kind)}
              type="button"
            >
              {engineLabel[kind]}
            </button>
          ))}
        </fieldset>
      </PageHeader>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <form
            className="card-large space-y-4 p-5 sm:p-6"
            onSubmit={(event) => {
              event.preventDefault();
              factCheck.mutate({ text: script });
            }}
          >
            <label className="label block text-grey" htmlFor="script">
              El teu guió
            </label>
            <textarea
              className="min-h-40 w-full resize-y rounded-[14px] border border-line bg-paper p-4 text-[15px]/[22px] placeholder:text-grey focus:border-ampolla-2 focus:outline-none"
              id="script"
              onChange={(event) => setScript(event.target.value)}
              placeholder="Escriu o enganxa el teu text…"
              rows={6}
              value={script}
            />
            <div className="flex flex-wrap gap-2">
              <button
                className="button-primary grow sm:grow-0"
                disabled={
                  !script.trim() ||
                  factCheck.isPending ||
                  recording.status !== "idle"
                }
                type="submit"
              >
                <ScanSearch aria-hidden="true" className="size-4" />
                Comprova el guió
              </button>
              <button
                className={
                  recording.status === "recording"
                    ? "button-dark grow sm:grow-0"
                    : "button-secondary grow sm:grow-0"
                }
                disabled={
                  factCheck.isPending ||
                  recording.status === "requesting" ||
                  recording.status === "stopping"
                }
                onClick={
                  recording.status === "recording"
                    ? recording.stopRecording
                    : recording.startRecording
                }
                type="button"
              >
                {recording.status === "recording" ? (
                  <>
                    <Square aria-hidden="true" className="size-4" />
                    Atura i comprova
                  </>
                ) : (
                  <>
                    <Mic aria-hidden="true" className="size-4" />
                    Enregistra àudio
                  </>
                )}
              </button>
              <button
                className="button-secondary grow sm:grow-0"
                disabled={factCheck.isPending || recording.status !== "idle"}
                onClick={() => fileInputRef.current?.click()}
                type="button"
              >
                <Upload aria-hidden="true" className="size-4" />
                Puja àudio / vídeo
              </button>
              <input
                accept="audio/*,video/*"
                className="hidden"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) {
                    factCheck.mutate({ media: file });
                    event.target.value = "";
                  }
                }}
                ref={fileInputRef}
                type="file"
              />
            </div>

            {newsQuery.data && newsQuery.data.length > 0 && (
              <div className="space-y-3 border-t border-line pt-5">
                <p className="label text-grey">
                  Prova amb una notícia d'ara mateix
                </p>
                <ul className="grid gap-2 sm:grid-cols-2">
                  {newsQuery.data.slice(0, 4).map((article) => (
                    <li key={article.url}>
                      <button
                        className="source-row"
                        onClick={() => setScript(article.title)}
                        type="button"
                      >
                        <SourceRowContent
                          detail={article.source}
                          Icon={Newspaper}
                          title={article.title}
                          TrailingIcon={ChevronRight}
                        />
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </form>

          <div aria-live="polite" className="space-y-4">
            {recording.status === "requesting" && (
              <p className="text-sm text-grey">Esperant permís del micròfon…</p>
            )}
            {recording.status === "recording" && (
              <p className="flex items-center gap-2 text-sm font-medium">
                <span
                  aria-hidden="true"
                  className="pixel-pulse size-2.5 rounded-full bg-fusta"
                />
                Enregistrant…
              </p>
            )}
            {recording.error && (
              <p
                className="card flex items-center gap-3 p-4 text-sm"
                role="alert"
              >
                <CircleExclamationPoint
                  aria-hidden="true"
                  className="size-5 shrink-0 text-fusta-dark"
                />
                {recording.error}
              </p>
            )}
            {factCheck.isPending && (
              <div className="card-large flex flex-col items-start gap-4 p-5 sm:flex-row sm:items-center">
                <img
                  alt=""
                  className="pixel-pulse h-14 w-auto [animation-duration:1.2s]"
                  src={dotWaveformUrl}
                />
                <div className="space-y-2">
                  <VerdictChip verdict="checking" />
                  <p className="text-[15px]/[22px] text-grey">
                    Cercant fonts i comprovant afirmacions amb{" "}
                    {engineLabel[engine]}.
                  </p>
                </div>
              </div>
            )}
            {factCheck.isError && (
              <p
                className="card flex items-center gap-3 p-4 text-sm"
                role="alert"
              >
                <CircleExclamationPoint
                  aria-hidden="true"
                  className="size-5 shrink-0 text-fusta-dark"
                />
                No s'ha pogut completar la verificació. Torna-ho a provar.
              </p>
            )}
            {factCheck.data && (
              <section aria-labelledby="claims-heading" className="space-y-4">
                <div className="flex items-baseline justify-between gap-3">
                  <h2
                    className="font-display text-[26px]/[30px] font-bold tracking-[-0.6px]"
                    id="claims-heading"
                  >
                    Afirmacions
                  </h2>
                  <span className="text-sm text-grey">
                    {factCheck.data.claims.length} trobades
                  </span>
                </div>
                {factCheck.data.claims.length === 0 && (
                  <p className="card p-5 text-[15px] text-grey">
                    No s'han trobat afirmacions verificables.
                  </p>
                )}
                {factCheck.data.claims.map((claim) => (
                  <ClaimCard claim={claim} key={claim.text} />
                ))}
              </section>
            )}
          </div>
        </div>

        <aside
          aria-labelledby="history-heading"
          className="space-y-3 rounded-panel bg-paper-2 p-4 sm:p-5"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="label" id="history-heading">
              {isAdmin ? "Totes les verificacions" : "Les teves verificacions"}
            </h2>
            <span className="text-xs text-grey">Web · iOS · Android</span>
          </div>
          {historyQuery.isPending && (
            <p className="text-sm text-grey">Carregant historial…</p>
          )}
          {historyQuery.data && historyQuery.data.length === 0 && (
            <p className="text-sm text-grey">
              Encara no hi ha verificacions guardades.
            </p>
          )}
          <div className="space-y-2">
            {historyQuery.data?.map((item) => (
              <HistoryItem
                check={item}
                key={item.id}
                onSelect={(text) => setScript(text)}
              />
            ))}
          </div>
        </aside>
      </div>
    </section>
  );
}
