import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUp,
  CircleExclamationPoint,
  History,
  Mic,
  Search,
  Sparkles,
  Square,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import dotWaveformUrl from "../../Brand/graphics/svg/falc-dot-waveform.svg";
import { AnalyticsChart, MetricCard } from "./AnalyticsChart";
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
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);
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
    <section
      aria-label={label}
      className="pb-40 lg:grid lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start lg:gap-6 lg:pb-0"
    >
      <div className="space-y-6">
        {header === null ? (
          <h1 className="font-display text-[30px] font-bold tracking-[-0.9px]">
            {label}
          </h1>
        ) : (
          <PageHeader
            description={header.description}
            eyebrow={header.eyebrow}
            title={header.title}
            titleId="dashboard-heading"
          />
        )}

        {dashboardQuery.isPending && (
          <div aria-hidden="true" className="grid gap-4 sm:grid-cols-3">
            {["first", "second", "third"].map((slot) => (
              <div
                className="card h-[132px] animate-pulse bg-paper-2"
                key={slot}
              />
            ))}
          </div>
        )}
        {numberPanels.length > 0 && (
          <div className="grid gap-4 sm:grid-cols-3">
            {numberPanels.map((panel) => (
              <MetricCard key={panel.query.title} panel={panel} />
            ))}
          </div>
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
        <div className="grid gap-4 lg:grid-cols-2">
          {chartPanels.map((panel) => (
            <div
              className={panel.chart === "line" ? "lg:col-span-2" : ""}
              key={panel.query.title}
            >
              <AnalyticsChart panel={panel} />
            </div>
          ))}
        </div>
      </div>
      <aside
        aria-label="Pregunta"
        className="fixed inset-x-0 bottom-0 z-30 flex max-h-[70dvh] flex-col border-t border-line bg-white shadow-[0_-8px_30px_rgb(20_20_20/0.08)] lg:sticky lg:top-[88px] lg:z-auto lg:h-[calc(100dvh-144px)] lg:max-h-none lg:rounded-[24px] lg:border lg:shadow-none"
      >
        <div className="min-h-0 flex-1 overflow-y-auto p-3 lg:p-4">
          <div className="flex min-h-full flex-col justify-end gap-4">
            {selectedAnswer === null &&
              !question.isPending &&
              !isHistoryOpen && (
                <img
                  alt=""
                  className="m-auto hidden h-16 w-auto opacity-25 lg:block"
                  src={dotWaveformUrl}
                />
              )}
            <div aria-live="polite" className="space-y-4">
              {recording.status === "recording" && (
                <p className="flex items-center gap-2 text-sm font-medium">
                  <span
                    aria-hidden="true"
                    className="pixel-pulse size-2.5 rounded-full bg-fals"
                  />
                  Escoltant la pregunta…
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
              {(question.isPending || reopen.isPending) && (
                <div className="card flex items-center gap-4 p-5">
                  <img
                    alt=""
                    className="pixel-pulse h-10 w-auto [animation-duration:1.2s]"
                    src={dotWaveformUrl}
                  />
                  <div className="space-y-1.5">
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
              {selectedAnswer !== null && (
                <AnalyticsChart
                  height={320}
                  isSqlShown
                  onClose={() => {
                    setSelectedAnswer(null);
                    setSelectedQuestionId("");
                  }}
                  panel={selectedAnswer.panel}
                  title={selectedAnswer.question}
                />
              )}
            </div>

            {isHistoryOpen ? (
              <ul aria-label="Historial" className="space-y-1">
                {history.map(({ id, question: asked, asked_at: askedAt }) => (
                  <li key={id}>
                    <button
                      aria-current={
                        id === selectedQuestionId ? "true" : undefined
                      }
                      className="source-row gap-3 p-3 text-[14px] aria-[current=true]:bg-salvia aria-[current=true]:font-bold"
                      disabled={reopen.isPending}
                      onClick={() => {
                        setSelectedQuestionId(id);
                        setIsHistoryOpen(false);
                        reopen.mutate(id);
                      }}
                      type="button"
                    >
                      <span className="min-w-0 flex-1">{asked}</span>
                      <time
                        className="shrink-0 text-xs font-normal text-grey"
                        dateTime={askedAt}
                      >
                        {new Date(askedAt).toLocaleString("ca", {
                          day: "numeric",
                          month: "short",
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </time>
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              selectedAnswer === null &&
              !question.isPending &&
              !reopen.isPending && (
                <ul
                  aria-label="Exemples"
                  className="flex gap-2 overflow-x-auto pb-1 lg:flex-wrap lg:overflow-visible"
                >
                  {exampleQuestions
                    .filter((example) =>
                      history.every(({ question: asked }) => asked !== example),
                    )
                    .map((example) => (
                      <li className="shrink-0 lg:shrink" key={example}>
                        <button
                          className="chip-button whitespace-nowrap lg:whitespace-normal"
                          disabled={isBusy}
                          onClick={() => {
                            setDraft(example);
                            question.mutate({ text: example });
                          }}
                          type="button"
                        >
                          <Sparkles
                            aria-hidden="true"
                            className="size-3.5 shrink-0 text-fusta"
                          />
                          {example}
                        </button>
                      </li>
                    ))}
                </ul>
              )
            )}
          </div>
        </div>
        <form
          className="border-t border-line p-3"
          onSubmit={(event) => {
            event.preventDefault();
            setIsHistoryOpen(false);
            if (draft.trim()) question.mutate({ text: draft.trim() });
          }}
        >
          <div className="flex items-center gap-1.5 rounded-full border border-line bg-paper py-1.5 pr-1.5 pl-4 transition-colors focus-within:border-ampolla-2">
            <Search aria-hidden="true" className="size-5 shrink-0 text-grey" />
            <input
              aria-label="Què vols saber?"
              className="min-w-0 flex-1 bg-transparent px-1 py-2 text-[15px] placeholder:text-grey focus-visible:outline-none"
              onChange={(event) => setDraft(event.target.value)}
              placeholder={exampleQuestions[0]}
              value={draft}
            />
            <button
              aria-label="Historial"
              aria-pressed={isHistoryOpen}
              className="relative flex size-10 shrink-0 items-center justify-center rounded-full text-ink transition-colors hover:bg-paper-2 aria-pressed:bg-salvia aria-pressed:text-ampolla"
              disabled={history.length === 0}
              onClick={() => setIsHistoryOpen(!isHistoryOpen)}
              title="Historial"
              type="button"
            >
              <History aria-hidden="true" className="size-5" />
              {history.length > 0 && (
                <span className="absolute top-0.5 right-0.5 min-w-4 rounded-full bg-ampolla px-1 text-center text-[10px]/4 font-bold text-white tabular-nums">
                  {history.length}
                </span>
              )}
            </button>
            {recording.status === "recording" ? (
              <button
                aria-label="Atura i pregunta"
                className="flex size-10 shrink-0 items-center justify-center rounded-full bg-fals text-white"
                onClick={recording.stop}
                title="Atura i pregunta"
                type="button"
              >
                <Square aria-hidden="true" className="size-4 fill-current" />
              </button>
            ) : (
              <button
                aria-label="Pregunta amb la veu"
                className="flex size-10 shrink-0 items-center justify-center rounded-full text-ink transition-colors hover:bg-paper-2"
                disabled={question.isPending}
                onClick={recording.start}
                title="Pregunta amb la veu"
                type="button"
              >
                <Mic aria-hidden="true" className="size-5" />
              </button>
            )}
            <button
              aria-label="Pregunta"
              className="flex size-10 shrink-0 items-center justify-center rounded-full bg-ampolla text-white transition-opacity"
              disabled={isBusy || !draft.trim()}
              title="Pregunta"
              type="submit"
            >
              <ArrowUp aria-hidden="true" className="size-5" />
            </button>
          </div>
        </form>
      </aside>
    </section>
  );
}
