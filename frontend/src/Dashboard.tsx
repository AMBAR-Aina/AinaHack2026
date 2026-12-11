import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { AnalyticsChart } from "./AnalyticsChart";
import {
  type AnalyticsAnswer,
  askAnalyticsQuestion,
  askSpokenAnalyticsQuestion,
  fetchAnalyticsDashboard,
} from "./api";

type Question = { text: string } | { media: Blob };
type RecordingStatus = "idle" | "recording";

const exampleQuestions = [
  "Quantes afirmacions falses hem detectat a TikTok aquest mes?",
  "Evolució setmanal de les fake news de salut",
  "Quin percentatge de bulos hi ha per plataforma?",
  "Quines afirmacions falses sobre immigració tenen més visualitzacions?",
];

function useQuestionRecorder(submit: (media: Blob) => void) {
  const [status, setStatus] = useState<RecordingStatus>("idle");
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);

  useEffect(() => {
    return () => {
      for (const track of recorder.current?.stream.getTracks() ?? []) {
        track.stop();
      }
    };
  }, []);

  async function start() {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const activeRecorder = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      activeRecorder.ondataavailable = (event) => chunks.push(event.data);
      activeRecorder.onstop = () => {
        for (const track of stream.getTracks()) track.stop();
        recorder.current = null;
        setStatus("idle");
        const audio = new Blob(chunks, { type: activeRecorder.mimeType });
        if (audio.size > 0) {
          submit(audio);
        } else {
          setError("No s'ha enregistrat cap àudio.");
        }
      };
      recorder.current = activeRecorder;
      activeRecorder.start();
      setStatus("recording");
    } catch {
      setError("No s'ha pogut accedir al micròfon.");
    }
  }

  function stop() {
    recorder.current?.stop();
  }

  return { error, status, start, stop };
}

export function Dashboard({ accessToken }: { accessToken: string }) {
  const [draft, setDraft] = useState("");
  const [answers, setAnswers] = useState<
    { id: number; answer: AnalyticsAnswer }[]
  >([]);
  const nextAnswerId = useRef(0);
  const dashboardQuery = useQuery({
    queryKey: ["analytics-dashboard"],
    queryFn: () => fetchAnalyticsDashboard(accessToken),
  });
  const question = useMutation({
    mutationFn: (input: Question) =>
      "text" in input
        ? askAnalyticsQuestion(input.text, accessToken)
        : askSpokenAnalyticsQuestion(input.media, accessToken),
    onSuccess: (answer) => {
      nextAnswerId.current += 1;
      const id = nextAnswerId.current;
      setAnswers((previous) => [{ id, answer }, ...previous]);
    },
  });
  const recording = useQuestionRecorder((media) => question.mutate({ media }));
  const isBusy = question.isPending || recording.status === "recording";
  const panels = dashboardQuery.data ?? [];
  const numberPanels = panels.filter((panel) => panel.chart === "number");
  const chartPanels = panels.filter((panel) => panel.chart !== "number");

  return (
    <section aria-labelledby="dashboard-heading" className="space-y-6">
      <div>
        <p className="eyebrow">Dades sintètiques</p>
        <h1 className="screen-title" id="dashboard-heading">
          Tauler de fake news
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          Pregunta amb la veu o per escrit. Falç converteix la pregunta en SQL
          sobre 3.000 deteccions inventades dels últims 90 dies i la dibuixa.
        </p>
      </div>

      <form
        className="editor-card"
        onSubmit={(event) => {
          event.preventDefault();
          if (draft.trim()) question.mutate({ text: draft.trim() });
        }}
      >
        <label className="font-bold" htmlFor="analytics-question">
          Què vols saber?
        </label>
        <input
          className="rounded-xl border border-stone-200 bg-[#faf8f2] p-3"
          id="analytics-question"
          onChange={(event) => setDraft(event.target.value)}
          placeholder={exampleQuestions[0]}
          value={draft}
        />
        <div className="grid grid-cols-2 gap-2">
          <button
            className="primary-button"
            disabled={isBusy || !draft.trim()}
            type="submit"
          >
            Pregunta
          </button>
          {recording.status === "recording" ? (
            <button
              className="secondary-button"
              onClick={recording.stop}
              type="button"
            >
              Atura i pregunta
            </button>
          ) : (
            <button
              className="secondary-button"
              disabled={question.isPending}
              onClick={recording.start}
              type="button"
            >
              Pregunta amb la veu
            </button>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {exampleQuestions.map((example) => (
            <button
              className="news-chip"
              disabled={isBusy}
              key={example}
              onClick={() => {
                setDraft(example);
                question.mutate({ text: example });
              }}
              type="button"
            >
              {example}
            </button>
          ))}
        </div>
        <p aria-live="polite" className="text-sm text-slate-600">
          {recording.status === "recording" && "Escoltant… "}
          {question.isPending && "Escrivint la consulta… "}
          {recording.error}
          {question.error?.message}
        </p>
      </form>

      {answers.map(({ id, answer }) => (
        <div className="space-y-2" key={id}>
          <p className="text-sm">
            <span className="font-semibold">Pregunta:</span> {answer.question}
          </p>
          <AnalyticsChart panel={answer.panel} />
        </div>
      ))}

      {dashboardQuery.isPending && (
        <p className="text-sm text-slate-600">Carregant el tauler…</p>
      )}
      {dashboardQuery.error && (
        <p className="text-sm text-red-700">{dashboardQuery.error.message}</p>
      )}
      <div className="grid gap-3 sm:grid-cols-3">
        {numberPanels.map((panel) => (
          <AnalyticsChart key={panel.query.title} panel={panel} />
        ))}
      </div>
      <div className="grid gap-3 lg:grid-cols-2">
        {chartPanels.map((panel) => (
          <AnalyticsChart key={panel.query.title} panel={panel} />
        ))}
      </div>
    </section>
  );
}
