import { useMutation, useQuery } from "@tanstack/react-query";
import { Mic, Search, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { AnalyticsChart } from "./AnalyticsChart";
import {
  type AnalyticsAnswer,
  askAnalyticsQuestion,
  askSpokenAnalyticsQuestion,
  fetchAnalyticsDashboard,
} from "./api";
import { PageHeader } from "./PageHeader";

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
    <section aria-labelledby="dashboard-heading" className="space-y-10">
      <PageHeader
        description="Pregunta amb la veu o per escrit. Falç converteix la pregunta en SQL sobre 3.000 deteccions inventades dels últims 90 dies i la dibuixa."
        eyebrow="Dades sintètiques"
        title="Tauler de fake news."
        titleId="dashboard-heading"
      />

      <form
        className="card-large space-y-4 p-5 sm:p-6"
        onSubmit={(event) => {
          event.preventDefault();
          if (draft.trim()) question.mutate({ text: draft.trim() });
        }}
      >
        <label className="label block text-grey" htmlFor="analytics-question">
          Què vols saber?
        </label>
        <input
          className="w-full rounded-[14px] border border-line bg-paper p-4 text-[15px]/[22px] placeholder:text-grey focus:border-ampolla-2 focus:outline-none"
          id="analytics-question"
          onChange={(event) => setDraft(event.target.value)}
          placeholder={exampleQuestions[0]}
          value={draft}
        />
        <div className="flex flex-wrap gap-2">
          <button
            className="button-primary grow sm:grow-0"
            disabled={isBusy || !draft.trim()}
            type="submit"
          >
            <Search aria-hidden="true" className="size-4" />
            Pregunta
          </button>
          {recording.status === "recording" ? (
            <button
              className="button-dark grow sm:grow-0"
              onClick={recording.stop}
              type="button"
            >
              <Square aria-hidden="true" className="size-4" />
              Atura i pregunta
            </button>
          ) : (
            <button
              className="button-secondary grow sm:grow-0"
              disabled={question.isPending}
              onClick={recording.start}
              type="button"
            >
              <Mic aria-hidden="true" className="size-4" />
              Pregunta amb la veu
            </button>
          )}
        </div>
        <div className="space-y-3 border-t border-line pt-5">
          <p className="label text-grey">Prova amb una d'aquestes</p>
          <ul className="grid gap-2 sm:grid-cols-2">
            {exampleQuestions.map((example) => (
              <li key={example}>
                <button
                  className="source-row text-[14px]"
                  disabled={isBusy}
                  onClick={() => {
                    setDraft(example);
                    question.mutate({ text: example });
                  }}
                  type="button"
                >
                  {example}
                </button>
              </li>
            ))}
          </ul>
        </div>
        <p aria-live="polite" className="text-sm text-grey">
          {recording.status === "recording" && "Escoltant… "}
          {question.isPending && "Escrivint la consulta… "}
          {recording.error}
          {question.error?.message}
        </p>
      </form>

      {answers.map(({ id, answer }) => (
        <div className="space-y-3" key={id}>
          <p className="text-[15px]">
            <span className="font-bold">Pregunta:</span> {answer.question}
          </p>
          <AnalyticsChart panel={answer.panel} />
        </div>
      ))}

      {dashboardQuery.isPending && (
        <p className="text-sm text-grey">Carregant el tauler…</p>
      )}
      {dashboardQuery.error && (
        <p className="text-sm text-fals">{dashboardQuery.error.message}</p>
      )}
      <div className="grid gap-4 sm:grid-cols-3">
        {numberPanels.map((panel) => (
          <AnalyticsChart key={panel.query.title} panel={panel} />
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {chartPanels.map((panel) => (
          <AnalyticsChart key={panel.query.title} panel={panel} />
        ))}
      </div>
    </section>
  );
}
