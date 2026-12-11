import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import {
  createAudioFactCheck,
  createFactCheck,
  type EngineKind,
  type FactCheck,
  fetchLiveNews,
  fetchRecentFactChecks,
  type StoredFactCheck,
} from "./api";
import { VerdictTag } from "./VerdictTag";

type StudioInput = { text: string } | { media: Blob };
type RecordingStatus = "idle" | "requesting" | "recording" | "stopping";

function stopMicrophone(stream: MediaStream) {
  for (const track of stream.getTracks()) {
    track.stop();
  }
}

function ClaimCard({ claim }: { claim: FactCheck["claims"][number] }) {
  return (
    <details className="claim-card" open>
      <summary>
        <VerdictTag verdict={claim.verdict} />
        <span className="block font-bold">{claim.text}</span>
      </summary>
      <div className="space-y-3 border-t border-stone-200 pt-3 text-sm leading-relaxed">
        <p>{claim.reason}</p>
        {claim.suggested_rewrite && (
          <p className="rounded-xl bg-stone-100 p-3">
            <strong className="block">Correcció suggerida</strong>
            {claim.suggested_rewrite}
          </p>
        )}
        {claim.sources.length > 0 && (
          <div>
            <p className="font-bold">Fonts</p>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              {claim.sources.map((source) => (
                <li key={source.url}>
                  <a
                    className="break-words font-medium underline underline-offset-2"
                    href={source.url}
                    rel="noreferrer"
                    target="_blank"
                  >
                    {source.title}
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
  return (
    <button
      className="history-card w-full text-left"
      onClick={() => onSelect(check.input_text)}
      type="button"
    >
      <div className="flex items-center justify-between gap-2">
        {firstClaim ? (
          <VerdictTag verdict={firstClaim.verdict} />
        ) : (
          <span className="meta-chip">Sense afirmacions</span>
        )}
        <span className="text-[11px] font-semibold text-slate-500 uppercase">
          {check.source_kind}
        </span>
      </div>
      <p className="mt-2 line-clamp-2 text-xs font-bold text-slate-900">
        {check.input_text}
      </p>
      {firstClaim && (
        <p className="mt-1 line-clamp-2 text-xs text-slate-600">
          {firstClaim.reason}
        </p>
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
    <section aria-labelledby="studio-heading" className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Per a creadors</p>
          <h1 id="studio-heading" className="screen-title">
            Comprova el teu guió.
          </h1>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-slate-700">
            Enganxa un text, enregistra àudio o puja un clip curt en català (o
            qualsevol idioma) per revisar afirmacions abans de publicar.
          </p>
        </div>
        <fieldset aria-label="Motor de verificació" className="pill-toggle">
          <button
            aria-pressed={engine === "openai"}
            onClick={() => setEngine("openai")}
            type="button"
          >
            OpenAI + 3Cat RSS
          </button>
          <button
            aria-pressed={engine === "bsc"}
            onClick={() => setEngine("bsc")}
            type="button"
          >
            BSC AINA
          </button>
        </fieldset>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1.35fr_1fr]">
        <div className="space-y-4">
          <form
            className="editor-card"
            onSubmit={(event) => {
              event.preventDefault();
              factCheck.mutate({ text: script });
            }}
          >
            <label className="text-sm font-bold" htmlFor="script">
              El teu guió
            </label>
            <textarea
              id="script"
              onChange={(event) => setScript(event.target.value)}
              placeholder="Escriu o enganxa el teu text…"
              rows={5}
              value={script}
            />
            <div className="grid gap-2 sm:grid-cols-3">
              <button
                className="primary-button"
                disabled={
                  !script.trim() ||
                  factCheck.isPending ||
                  recording.status !== "idle"
                }
                type="submit"
              >
                Comprova el guió
              </button>
              <button
                className="secondary-button"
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
                {recording.status === "recording"
                  ? "Atura i comprova"
                  : "Enregistra àudio"}
              </button>
              <button
                className="secondary-button"
                disabled={factCheck.isPending || recording.status !== "idle"}
                onClick={() => fileInputRef.current?.click()}
                type="button"
              >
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
              <div className="space-y-1.5 border-t border-stone-200 pt-3">
                <p className="text-xs font-bold text-slate-600">
                  Prova amb una notícia d'ara mateix (3Cat / VilaWeb):
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {newsQuery.data.slice(0, 4).map((article) => (
                    <button
                      className="news-chip"
                      key={article.url}
                      onClick={() => setScript(article.title)}
                      type="button"
                    >
                      {article.source}: {article.title.slice(0, 52)}…
                    </button>
                  ))}
                </div>
              </div>
            )}
          </form>

          <div aria-live="polite" className="space-y-3 text-sm">
            {recording.status === "requesting" && (
              <p>Esperant permís del micròfon…</p>
            )}
            {recording.status === "recording" && <p>Enregistrant…</p>}
            {recording.error && <p role="alert">{recording.error}</p>}
            {factCheck.isPending && (
              <p className="font-semibold text-slate-700">
                Cercant fonts i comprovant afirmacions (
                {engine === "bsc" ? "BSC AINA" : "OpenAI + 3Cat RSS"})…
              </p>
            )}
            {factCheck.isError && (
              <p role="alert">
                No s'ha pogut completar la verificació. Torna-ho a provar.
              </p>
            )}
            {factCheck.data && (
              <section aria-labelledby="claims-heading" className="space-y-3">
                <h2 id="claims-heading" className="text-lg font-black">
                  Afirmacions
                </h2>
                {factCheck.data.claims.length === 0 && (
                  <p>No s'han trobat afirmacions verificables.</p>
                )}
                {factCheck.data.claims.map((claim) => (
                  <ClaimCard claim={claim} key={claim.text} />
                ))}
              </section>
            )}
          </div>
        </div>

        <aside className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-black tracking-wide text-slate-800 uppercase">
              {isAdmin ? "Totes les verificacions" : "Les teves verificacions"}
            </h2>
            <span className="text-xs text-slate-500">Web · iOS · Android</span>
          </div>
          {historyQuery.isPending && (
            <p className="text-xs text-slate-500">Carregant historial…</p>
          )}
          {historyQuery.data && historyQuery.data.length === 0 && (
            <p className="text-xs text-slate-500">
              Encara no hi ha verificacions guardades.
            </p>
          )}
          <div className="space-y-2.5">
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
