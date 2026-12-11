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
  createTranscription,
  type EngineKind,
  type FactCheck,
  fetchLiveNews,
  fetchRecentFactChecks,
  type StoredFactCheck,
  type SttKind,
} from "./api";
import { PageHeader } from "./PageHeader";
import { type Verdict, VerdictChip } from "./Verdict";

type StudioInput = { text: string } | { media: Blob };
type RecordingStatus = "idle" | "requesting" | "recording";
type Claim = FactCheck["claims"][number];
type Phrase =
  | { id: number; state: "transcribing" }
  | { id: number; state: "untranscribed" }
  | { id: number; state: "checking"; text: string }
  | { id: number; state: "unchecked"; text: string }
  | { id: number; state: "checked"; text: string; claims: Claim[] };

const readIntervalMilliseconds = 100;
const speechMinRms = 0.01;
const speechToNoiseRatio = 2.5;
const noiseFloorWindowReads = 30;
const minPhraseSpeechSeconds = 2;
const minSpeechSeconds = 0.3;
const pauseSeconds = 0.7;
const maxPhraseSeconds = 12;
const verdictSeverity: Verdict[] = ["green", "amber", "red"];
const phraseClassName =
  "rounded-[10px] bg-paper px-3 py-2 text-[15px]/[22px] data-[verdict]:bg-(--verdict)/12";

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

function ClaimCard({ claim }: { claim: Claim }) {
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

function ClaimsSection({ claims }: { claims: Claim[] }) {
  return (
    <section aria-labelledby="claims-heading" className="space-y-4">
      <div className="flex items-baseline justify-between gap-3">
        <h2
          className="font-display text-[22px]/[26px] font-bold tracking-[-0.5px]"
          id="claims-heading"
        >
          Afirmacions
        </h2>
        <span className="text-sm text-grey">{claims.length} trobades</span>
      </div>
      {claims.length === 0 && (
        <p className="card p-5 text-[15px] text-grey">
          No s'han trobat afirmacions verificables.
        </p>
      )}
      {claims.map((claim) => (
        <ClaimCard claim={claim} key={claim.text} />
      ))}
    </section>
  );
}

function mostSevereVerdict(claims: Claim[]): Verdict | undefined {
  return claims
    .map((claim) => claim.verdict)
    .sort((a, b) => verdictSeverity.indexOf(b) - verdictSeverity.indexOf(a))[0];
}

function TranscriptPhrase({ phrase }: { phrase: Phrase }) {
  switch (phrase.state) {
    case "transcribing":
      return (
        <li className={`${phraseClassName} text-grey`} data-verdict="checking">
          Transcrivint…
        </li>
      );
    case "untranscribed":
      return (
        <li className={`${phraseClassName} text-grey`} data-verdict="red">
          No s'ha pogut transcriure aquest fragment.
        </li>
      );
    case "checking":
      return (
        <li className={phraseClassName} data-verdict="checking">
          {phrase.text}
        </li>
      );
    case "unchecked":
      return <li className={`${phraseClassName} text-grey`}>{phrase.text}</li>;
    case "checked":
      return (
        <li
          className={phraseClassName}
          data-verdict={mostSevereVerdict(phrase.claims)}
        >
          {phrase.text}
        </li>
      );
  }
}

function TranscriptCard({ phrases }: { phrases: Phrase[] }) {
  return (
    <section
      aria-labelledby="transcript-heading"
      className="card space-y-3 p-5"
    >
      <div className="space-y-1">
        <h2 className="label" id="transcript-heading">
          El que has dit
        </h2>
        <p className="text-xs text-grey">
          Cada frase es pinta amb el veredicte de la seva afirmació més greu.
        </p>
      </div>
      <ol className="space-y-2">
        {phrases.map((phrase) => (
          <TranscriptPhrase key={phrase.id} phrase={phrase} />
        ))}
      </ol>
    </section>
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

function startPhraseRecorder(
  stream: MediaStream,
  onPhrase: (audio: Blob) => void,
): (hasSpeech: boolean) => void {
  const recorder = new MediaRecorder(stream);
  const chunks: Blob[] = [];
  recorder.ondataavailable = (event) => chunks.push(event.data);
  recorder.start();
  return (hasSpeech) => {
    if (hasSpeech) {
      recorder.onstop = () =>
        onPhrase(new Blob(chunks, { type: recorder.mimeType }));
    }
    recorder.stop();
  };
}

function recordPhrases(
  stream: MediaStream,
  onPhrase: (audio: Blob) => void,
): (keepLastPhrase: boolean) => void {
  const context = new AudioContext();
  const analyser = context.createAnalyser();
  context.createMediaStreamSource(stream).connect(analyser);
  const samples = new Float32Array(analyser.fftSize);
  const recentRms: number[] = [];
  const readSeconds = readIntervalMilliseconds / 1000;
  let stopPhrase = startPhraseRecorder(stream, onPhrase);
  let phraseSeconds = 0;
  let speechSeconds = 0;
  let trailingSilenceSeconds = 0;
  const timer = window.setInterval(() => {
    analyser.getFloatTimeDomainData(samples);
    const rms = Math.sqrt(
      samples.reduce((sum, sample) => sum + sample * sample, 0) /
        samples.length,
    );
    recentRms.push(rms);
    if (recentRms.length > noiseFloorWindowReads) recentRms.shift();
    phraseSeconds += readSeconds;
    if (
      rms >= Math.max(speechMinRms, Math.min(...recentRms) * speechToNoiseRatio)
    ) {
      speechSeconds += readSeconds;
      trailingSilenceSeconds = 0;
    } else {
      trailingSilenceSeconds += readSeconds;
    }
    const isPhraseOver =
      speechSeconds >= minPhraseSpeechSeconds &&
      trailingSilenceSeconds >= pauseSeconds;
    if (isPhraseOver || phraseSeconds >= maxPhraseSeconds) {
      stopPhrase(speechSeconds >= minSpeechSeconds);
      stopPhrase = startPhraseRecorder(stream, onPhrase);
      phraseSeconds = 0;
      speechSeconds = 0;
      trailingSilenceSeconds = 0;
    }
  }, readIntervalMilliseconds);
  return (keepLastPhrase) => {
    window.clearInterval(timer);
    stopPhrase(keepLastPhrase && speechSeconds >= minSpeechSeconds);
    stopMicrophone(stream);
    void context.close();
  };
}

function useLiveRecording(onPhrase: (audio: Blob) => void) {
  const [status, setStatus] = useState<RecordingStatus>("idle");
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  const stopPhrases = useRef<((keepLastPhrase: boolean) => void) | null>(null);

  useEffect(() => {
    return () => {
      request.current?.abort();
      stopPhrases.current?.(false);
    };
  }, []);

  function startRecording() {
    const recordingRequest = new AbortController();
    request.current = recordingRequest;
    setError("");
    setStatus("requesting");
    navigator.mediaDevices.getUserMedia({ audio: true }).then(
      (stream) => {
        if (recordingRequest.signal.aborted) {
          stopMicrophone(stream);
        } else {
          stopPhrases.current = recordPhrases(stream, onPhrase);
          setStatus("recording");
        }
      },
      () => {
        if (!recordingRequest.signal.aborted) {
          setStatus("idle");
          setError("No s'ha pogut accedir al micròfon.");
        }
      },
    );
  }

  function stopRecording() {
    stopPhrases.current?.(true);
    stopPhrases.current = null;
    setStatus("idle");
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
  const [phrases, setPhrases] = useState<Phrase[]>([]);
  const nextPhraseId = useRef(0);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const queryClient = useQueryClient();
  const stt: SttKind = engine === "bsc" ? "bsc-ca" : "elevenlabs";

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
        : createAudioFactCheck(input.media, accessToken, { engine, stt }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["fact-checks"] });
    },
  });

  const transcription = useMutation({
    mutationFn: (audio: Blob) => createTranscription(audio, stt),
  });

  const phraseCheck = useMutation({
    mutationFn: (text: string) =>
      createFactCheck(text, accessToken, { engine }),
  });

  function updatePhrase(phrase: Phrase) {
    setPhrases((current) =>
      current.map((existing) =>
        existing.id === phrase.id ? phrase : existing,
      ),
    );
  }

  function checkPhrase(id: number, text: string) {
    updatePhrase({ id, state: "checking", text });
    phraseCheck.mutateAsync(text).then(
      (result) =>
        updatePhrase({ id, state: "checked", text, claims: result.claims }),
      () => updatePhrase({ id, state: "unchecked", text }),
    );
  }

  function addPhrase(audio: Blob) {
    const id = nextPhraseId.current++;
    setPhrases((current) => [...current, { id, state: "transcribing" }]);
    transcription.mutateAsync(audio).then(
      (transcript) => {
        const text = transcript.trim();
        if (text) {
          checkPhrase(id, text);
        } else {
          setPhrases((current) => current.filter((phrase) => phrase.id !== id));
        }
      },
      () => updatePhrase({ id, state: "untranscribed" }),
    );
  }

  function checkInput(input: StudioInput) {
    setPhrases([]);
    factCheck.mutate(input);
  }

  const recording = useLiveRecording(addPhrase);
  const isLivePending = phrases.some(
    (phrase) => phrase.state === "transcribing" || phrase.state === "checking",
  );
  const liveClaims = phrases.flatMap((phrase) =>
    phrase.state === "checked" ? phrase.claims : [],
  );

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
              checkInput({ text: script });
            }}
          >
            <label className="label block text-grey" htmlFor="script">
              El teu guió
            </label>
            <textarea
              className="min-h-40 w-full resize-y rounded-[14px] border border-line bg-paper p-4 text-[15px]/[22px] placeholder:text-grey focus:border-ampolla-2"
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
                  (recording.status === "idle" && isLivePending)
                }
                onClick={() => {
                  if (recording.status === "recording") {
                    recording.stopRecording();
                  } else {
                    factCheck.reset();
                    setPhrases([]);
                    recording.startRecording();
                  }
                }}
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
                    checkInput({ media: file });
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
                Enregistrant… cada frase apareix quan fas una pausa
              </p>
            )}
            {recording.status === "idle" && isLivePending && (
              <p className="text-sm text-grey">
                Acabant de verificar les últimes frases…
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
            {phrases.length > 0 && <TranscriptCard phrases={phrases} />}
            {phrases.length > 0 &&
              (liveClaims.length > 0 ||
                (recording.status === "idle" && !isLivePending)) && (
                <ClaimsSection claims={liveClaims} />
              )}
            {factCheck.data && <ClaimsSection claims={factCheck.data.claims} />}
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
