import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { createAudioFactCheck, createFactCheck, type FactCheck } from "./api";
import { VerdictTag } from "./VerdictTag";

type StudioInput = { text: string } | { audio: Blob };
type RecordingStatus = "idle" | "requesting" | "recording" | "stopping";

function stopMicrophone(stream: MediaStream) {
  for (const track of stream.getTracks()) {
    track.stop();
  }
}

function ClaimCard({ claim }: { claim: FactCheck["claims"][number] }) {
  return (
    <details className="claim-card">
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
            submit({ audio });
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

export function Studio() {
  const [script, setScript] = useState("");
  const factCheck = useMutation({
    mutationFn: (input: StudioInput) =>
      "text" in input
        ? createFactCheck(input.text)
        : createAudioFactCheck(input.audio),
  });
  const recording = useRecording(factCheck.mutate);

  return (
    <section aria-labelledby="studio-heading">
      <p className="eyebrow">Per a creadors</p>
      <h1 id="studio-heading" className="screen-title">
        Comprova el teu guió.
      </h1>
      <p className="mt-2 mb-5 text-sm leading-relaxed text-slate-700">
        Enganxa el text o enregistra l'àudio en català per revisar les
        afirmacions abans de publicar.
      </p>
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
        <button
          className="primary-button"
          disabled={
            !script.trim() || factCheck.isPending || recording.status !== "idle"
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
            ? "Atura i comprova l'àudio"
            : "Enregistra àudio"}
        </button>
      </form>
      <div aria-live="polite" className="mt-4 space-y-3 text-sm">
        {recording.status === "requesting" && (
          <p>Esperant permís del micròfon…</p>
        )}
        {recording.status === "recording" && <p>Enregistrant…</p>}
        {recording.error && <p role="alert">{recording.error}</p>}
        {factCheck.isPending && <p>Cercant fonts i comprovant afirmacions…</p>}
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
    </section>
  );
}
