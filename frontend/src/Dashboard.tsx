import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronRight,
  CircleExclamationPoint,
  History,
  Mic,
  Search,
  Square,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import dotWaveformUrl from "../../Brand/graphics/svg/falc-dot-waveform.svg";
import { AnalyticsChart } from "./AnalyticsChart";
import {
  type AnalyticsAnswer,
  type AnalyticsRoot,
  askAnalyticsQuestion,
  askSpokenAnalyticsQuestion,
  fetchAnalyticsDashboard,
  fetchQuestionHistory,
  reopenAnalyticsQuestion,
} from "./api";
import { PageHeader } from "./PageHeader";
import { VerdictChip } from "./Verdict";

type Question = { text: string } | { media: Blob };
type RecordingStatus = "idle" | "recording";

type DatasetCopy = {
  root: AnalyticsRoot;
  label: string;
  header: { eyebrow: string; title: string; description: string } | null;
  exampleQuestions: readonly string[];
};

const datasets: Record<"synthetic" | "real", DatasetCopy> = {
  synthetic: {
    root: "/v1/analytics",
    label: "Tauler de fake news",
    header: {
      eyebrow: "Dades sintètiques",
      title: "Tauler de fake news.",
      description:
        "Pregunta amb la veu o per escrit. Falç converteix la pregunta en SQL sobre 3.000 deteccions inventades dels últims 90 dies i la dibuixa.",
    },
    exampleQuestions: [
      "Quantes afirmacions falses hem detectat a TikTok aquest mes?",
      "Evolució setmanal de les fake news de salut",
      "Quin percentatge de bulos hi ha per plataforma?",
      "Quines afirmacions falses sobre immigració tenen més visualitzacions?",
    ],
  },
  real: {
    root: "/v1/tauler",
    label: "Tauler",
    header: null,
    exampleQuestions: [
      "Quantes afirmacions falses hem verificat avui?",
      "Evolució per hora de les afirmacions falses",
      "Quin percentatge d'afirmacions falses hi ha per tema?",
      "Quines afirmacions falses s'han repetit més?",
    ],
  },
};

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

export function Dashboard({
  accessToken,
  dataset,
}: {
  accessToken: string;
  dataset: keyof typeof datasets;
}) {
  const { root, label, header, exampleQuestions } = datasets[dataset];
  const [draft, setDraft] = useState("");
  const [selectedAnswer, setSelectedAnswer] = useState<AnalyticsAnswer | null>(
    null,
  );
  const [selectedQuestionId, setSelectedQuestionId] = useState("");
  const [questionTab, setQuestionTab] = useState<"ask" | "history">("ask");
  const queryClient = useQueryClient();
  const dashboardQuery = useQuery({
    queryKey: ["analytics-dashboard", root],
    queryFn: () => fetchAnalyticsDashboard(root, accessToken),
  });
  const historyQuery = useQuery({
    queryKey: ["analytics-history", root],
    queryFn: () => fetchQuestionHistory(root, accessToken),
  });
  const history = historyQuery.data ?? [];
  const reopen = useMutation({
    mutationFn: (questionId: string) =>
      reopenAnalyticsQuestion(root, questionId, accessToken),
    onSuccess: setSelectedAnswer,
  });
  const question = useMutation({
    mutationFn: (input: Question) =>
      "text" in input
        ? askAnalyticsQuestion(root, input.text, accessToken)
        : askSpokenAnalyticsQuestion(root, input.media, accessToken),
    onSuccess: (answer) => {
      setSelectedAnswer(answer);
      setSelectedQuestionId("");
      void queryClient.invalidateQueries({
        queryKey: ["analytics-history", root],
      });
    },
  });
  const recording = useQuestionRecorder((media) => question.mutate({ media }));
  const isBusy = question.isPending || recording.status === "recording";
  const panels = dashboardQuery.data ?? [];
  const numberPanels = panels.filter((panel) => panel.chart === "number");
  const chartPanels = panels.filter((panel) => panel.chart !== "number");

  return (
    <section aria-label={label} className="space-y-10">
      {header !== null && (
        <PageHeader
          description={header.description}
          eyebrow={header.eyebrow}
          title={header.title}
          titleId="dashboard-heading"
        />
      )}

      <div className="space-y-3">
        <fieldset aria-label="Preguntes" className="segmented">
          <button
            aria-pressed={questionTab === "ask"}
            onClick={() => setQuestionTab("ask")}
            type="button"
          >
            <Search aria-hidden="true" className="size-4" />
            Pregunta
          </button>
          <button
            aria-pressed={questionTab === "history"}
            disabled={history.length === 0}
            onClick={() => setQuestionTab("history")}
            type="button"
          >
            <History aria-hidden="true" className="size-4" />
            Historial
            {history.length > 0 && (
              <span className="tabular-nums">{history.length}</span>
            )}
          </button>
        </fieldset>
        {questionTab === "history" ? (
          <ul className="card-large space-y-2 p-5 sm:p-6">
            {history.map(({ id, question: asked }) => (
              <li key={id}>
                <button
                  aria-current={id === selectedQuestionId ? "true" : undefined}
                  className="source-row text-[14px] aria-[current=true]:border-ampolla-2 aria-[current=true]:font-bold"
                  disabled={reopen.isPending}
                  onClick={() => {
                    setSelectedQuestionId(id);
                    reopen.mutate(id);
                  }}
                  type="button"
                >
                  <History
                    aria-hidden="true"
                    className="size-[18px] shrink-0 text-ampolla"
                  />
                  <span className="min-w-0 flex-1">{asked}</span>
                  <ChevronRight
                    aria-hidden="true"
                    className="size-4 shrink-0 text-grey"
                  />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <form
            className="card-large space-y-4 p-5 sm:p-6"
            onSubmit={(event) => {
              event.preventDefault();
              if (draft.trim()) question.mutate({ text: draft.trim() });
            }}
          >
            <label
              className="label block text-grey"
              htmlFor="analytics-question"
            >
              Què vols saber?
            </label>
            <input
              className="w-full rounded-[14px] border border-line bg-paper p-4 text-[14px]/[20px] placeholder:text-grey focus:border-ampolla-2"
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
                      <Search
                        aria-hidden="true"
                        className="size-[18px] shrink-0 text-ampolla"
                      />
                      <span className="min-w-0 flex-1">{example}</span>
                      <ChevronRight
                        aria-hidden="true"
                        className="size-4 shrink-0 text-grey"
                      />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </form>
        )}
      </div>

      <div aria-live="polite" className="space-y-4">
        {recording.status === "recording" && (
          <p className="flex items-center gap-2 text-sm font-medium">
            <span
              aria-hidden="true"
              className="pixel-pulse size-2.5 rounded-full bg-fusta"
            />
            Escoltant la pregunta…
          </p>
        )}
        {recording.error && (
          <p className="card flex items-center gap-3 p-4 text-sm" role="alert">
            <CircleExclamationPoint
              aria-hidden="true"
              className="size-5 shrink-0 text-fusta-dark"
            />
            {recording.error}
          </p>
        )}
        {question.isPending && (
          <div className="card-large flex flex-col items-start gap-4 p-5 sm:flex-row sm:items-center">
            <img
              alt=""
              className="pixel-pulse h-14 w-auto [animation-duration:1.2s]"
              src={dotWaveformUrl}
            />
            <div className="space-y-2">
              <VerdictChip verdict="checking" />
              <p className="text-[14px]/[20px] text-grey">
                Convertint la pregunta en SQL i generant el gràfic…
              </p>
            </div>
          </div>
        )}
        {[question.error, reopen.error, historyQuery.error].map(
          (error) =>
            error && (
              <p
                className="card flex items-center gap-3 p-4 text-sm"
                key={error.message}
                role="alert"
              >
                <CircleExclamationPoint
                  aria-hidden="true"
                  className="size-5 shrink-0 text-fusta-dark"
                />
                {error.message}
              </p>
            ),
        )}
      </div>

      {selectedAnswer !== null && (
        <div className="space-y-3">
          <p className="text-[14px]">
            <span className="font-bold">Pregunta:</span>{" "}
            {selectedAnswer.question}
          </p>
          <AnalyticsChart panel={selectedAnswer.panel} />
        </div>
      )}

      {dashboardQuery.isPending && (
        <p className="text-sm text-grey">Carregant el tauler…</p>
      )}
      {dashboardQuery.error && (
        <p className="card flex items-center gap-3 p-4 text-sm" role="alert">
          <CircleExclamationPoint
            aria-hidden="true"
            className="size-5 shrink-0 text-fusta-dark"
          />
          {dashboardQuery.error.message}
        </p>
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
