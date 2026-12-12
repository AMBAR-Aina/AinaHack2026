import { z } from "zod";

export type EngineKind = "openai" | "bsc";
export type SttKind = "elevenlabs" | "bsc-ca" | "bsc";

const claimSchema = z.object({
  text: z.string(),
  verdict: z.enum(["green", "amber", "red"]),
  reason: z.string(),
  suggested_rewrite: z.string(),
  sources: z.array(z.object({ title: z.string(), url: z.httpUrl() })),
});

const factCheckResponse = z.object({
  claims: z.array(claimSchema),
});

const storedFactCheckSchema = z.object({
  id: z.string(),
  input_text: z.string(),
  source_kind: z.enum(["text", "audio", "rss"]),
  created_at: z.string(),
  claims: z.array(claimSchema),
});

const factCheckHistoryResponse = z.object({
  checks: z.array(storedFactCheckSchema),
});

export const sessionSchema = z.object({
  access_token: z.string(),
  refresh_token: z.string(),
  expires_at: z.iso.datetime({ offset: true }),
  user: z.object({ id: z.string(), email: z.string() }),
});

const meSchema = z.object({
  id: z.string(),
  email: z.string(),
  is_admin: z.boolean(),
});

const errorDetailSchema = z.object({ detail: z.string() });

const newsArticleSchema = z.object({
  source: z.string(),
  title: z.string(),
  summary: z.string(),
  url: z.string(),
  published_at: z.string(),
});

const newsResponse = z.object({
  articles: z.array(newsArticleSchema),
});

const liveMetadataFields = {
  source_app: z.string().optional(),
  screen_kind: z
    .enum(["reel", "story", "feed", "messages", "other"])
    .optional(),
  detected_text: z.string().optional(),
};

export const liveDisplayMessageSchema = z.discriminatedUnion("state", [
  z.object({
    type: z.literal("display"),
    state: z.literal("hidden"),
    ...liveMetadataFields,
  }),
  z.object({
    type: z.literal("display"),
    state: z.literal("listening"),
    ...liveMetadataFields,
  }),
  z.object({
    type: z.literal("display"),
    state: z.literal("verdict"),
    verdict: z.enum(["green", "amber", "red"]),
    claim: z.string(),
    reason: z.string(),
    ...liveMetadataFields,
  }),
]);

const analyticsDimensionSchema = z.enum([
  "platform",
  "client",
  "source_kind",
  "topic",
  "language",
  "verdict",
  "claim_text",
]);

const analyticsPanelSchema = z.object({
  query: z.object({
    title: z.string(),
    metric: z.enum(["detections", "views", "false_share", "users"]),
    group_by: analyticsDimensionSchema.nullable(),
    time_bucket: z.enum(["none", "hour", "day", "week", "month"]),
    days_back: z.number(),
  }),
  chart: z.enum(["number", "bar", "pie", "line", "table"]),
  sql: z.string(),
  points: z.array(
    z.object({ label: z.string(), series: z.string(), value: z.number() }),
  ),
});

const analyticsDashboardResponse = z.object({
  panels: z.array(analyticsPanelSchema),
});

const analyticsAnswerResponse = z.object({
  question: z.string(),
  panel: analyticsPanelSchema,
});

const questionHistoryResponse = z.object({
  questions: z.array(
    z.object({ id: z.string(), question: z.string(), asked_at: z.string() }),
  ),
});

export type FactCheck = z.infer<typeof factCheckResponse>;
export type StoredFactCheck = z.infer<typeof storedFactCheckSchema>;
export type NewsArticle = z.infer<typeof newsArticleSchema>;
export type LiveDisplayMessage = z.infer<typeof liveDisplayMessageSchema>;
export type Session = z.infer<typeof sessionSchema>;
export type Me = z.infer<typeof meSchema>;
export type AnalyticsDimension = z.infer<typeof analyticsDimensionSchema>;
export type AnalyticsPanel = z.infer<typeof analyticsPanelSchema>;
export type AnalyticsAnswer = z.infer<typeof analyticsAnswerResponse>;
export type AnalyticsRoot = "/v1/analytics" | "/v1/tauler";
export type AskedQuestion = z.infer<
  typeof questionHistoryResponse
>["questions"][number];

function bearer(accessToken: string): { Authorization: string } {
  return { Authorization: `Bearer ${accessToken}` };
}

async function failureMessage(response: Response, route: string) {
  const parsed = errorDetailSchema.safeParse(await response.json());
  return parsed.success
    ? parsed.data.detail
    : `${route} answered ${response.status}`;
}

async function postCredentials(
  route: string,
  email: string,
  password: string,
): Promise<Response> {
  const response = await fetch(route, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) {
    throw new Error(await failureMessage(response, `POST ${route}`));
  }
  return response;
}

export async function inviteTester(email: string): Promise<void> {
  const response = await fetch("/v1/tester-requests", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  if (!response.ok) {
    throw new Error(await failureMessage(response, "POST /v1/tester-requests"));
  }
}

export async function signUp(email: string, password: string): Promise<void> {
  await postCredentials("/v1/auth/sign-up", email, password);
}

export async function signIn(
  email: string,
  password: string,
): Promise<Session> {
  const response = await postCredentials("/v1/auth/sign-in", email, password);
  return sessionSchema.parse(await response.json());
}

export function googleSignInUrl(redirectTo: string): string {
  return `/v1/auth/google?${new URLSearchParams({ redirect_to: redirectTo })}`;
}

export async function refreshSession(refreshToken: string): Promise<Session> {
  const response = await fetch("/v1/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!response.ok) {
    throw new Error(`POST /v1/auth/refresh answered ${response.status}`);
  }
  return sessionSchema.parse(await response.json());
}

export async function fetchMe(accessToken: string): Promise<Me> {
  const response = await fetch("/v1/me", { headers: bearer(accessToken) });
  if (!response.ok) {
    throw new Error(`GET /v1/me answered ${response.status}`);
  }
  return meSchema.parse(await response.json());
}

export async function createFactCheck(
  text: string,
  accessToken: string,
  options: { engine: EngineKind } = { engine: "openai" },
): Promise<FactCheck> {
  const response = await fetch("/v1/fact-checks", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...bearer(accessToken) },
    body: JSON.stringify({
      text,
      engine: options.engine,
      use_rss_context: true,
    }),
  });
  if (!response.ok) {
    throw new Error(`POST /v1/fact-checks answered ${response.status}`);
  }
  return factCheckResponse.parse(await response.json());
}

export async function createAudioFactCheck(
  media: Blob,
  accessToken: string,
  options: { engine: EngineKind; stt: SttKind } = {
    engine: "openai",
    stt: "elevenlabs",
  },
): Promise<FactCheck> {
  const body = new FormData();
  body.append("audio", media, "recording");
  const params = new URLSearchParams({
    engine: options.engine,
    stt: options.stt,
  });
  const response = await fetch(`/v1/fact-checks/audio?${params.toString()}`, {
    method: "POST",
    headers: bearer(accessToken),
    body,
  });
  if (!response.ok) {
    throw new Error(`POST /v1/fact-checks/audio answered ${response.status}`);
  }
  return factCheckResponse.parse(await response.json());
}

export async function fetchRecentFactChecks(
  accessToken: string,
  limit = 12,
): Promise<StoredFactCheck[]> {
  const response = await fetch(`/v1/fact-checks?limit=${limit}`, {
    headers: bearer(accessToken),
  });
  if (!response.ok) {
    throw new Error(`GET /v1/fact-checks answered ${response.status}`);
  }
  return factCheckHistoryResponse.parse(await response.json()).checks;
}

export async function fetchAnalyticsDashboard(
  root: AnalyticsRoot,
  accessToken: string,
): Promise<AnalyticsPanel[]> {
  const response = await fetch(`${root}/dashboard`, {
    headers: bearer(accessToken),
  });
  if (!response.ok) {
    throw new Error(await failureMessage(response, `GET ${root}/dashboard`));
  }
  return analyticsDashboardResponse.parse(await response.json()).panels;
}

export async function fetchQuestionHistory(
  root: AnalyticsRoot,
  accessToken: string,
): Promise<AskedQuestion[]> {
  const response = await fetch(`${root}/history`, {
    headers: bearer(accessToken),
  });
  if (!response.ok) {
    throw new Error(await failureMessage(response, `GET ${root}/history`));
  }
  return questionHistoryResponse.parse(await response.json()).questions;
}

export async function reopenAnalyticsQuestion(
  root: AnalyticsRoot,
  questionId: string,
  accessToken: string,
): Promise<AnalyticsAnswer> {
  const response = await fetch(`${root}/questions/${questionId}`, {
    headers: bearer(accessToken),
  });
  if (!response.ok) {
    throw new Error(
      await failureMessage(response, `GET ${root}/questions/${questionId}`),
    );
  }
  return analyticsAnswerResponse.parse(await response.json());
}

export async function askAnalyticsQuestion(
  root: AnalyticsRoot,
  question: string,
  accessToken: string,
): Promise<AnalyticsAnswer> {
  const response = await fetch(`${root}/questions`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...bearer(accessToken) },
    body: JSON.stringify({ question }),
  });
  if (!response.ok) {
    throw new Error(await failureMessage(response, `POST ${root}/questions`));
  }
  return analyticsAnswerResponse.parse(await response.json());
}

export async function askSpokenAnalyticsQuestion(
  root: AnalyticsRoot,
  media: Blob,
  accessToken: string,
): Promise<AnalyticsAnswer> {
  const body = new FormData();
  body.append("audio", media, "question");
  const response = await fetch(`${root}/questions/audio`, {
    method: "POST",
    headers: bearer(accessToken),
    body,
  });
  if (!response.ok) {
    throw new Error(
      await failureMessage(response, `POST ${root}/questions/audio`),
    );
  }
  return analyticsAnswerResponse.parse(await response.json());
}

export async function fetchLiveNews(): Promise<NewsArticle[]> {
  const response = await fetch("/v1/news");
  if (!response.ok) {
    throw new Error(`GET /v1/news answered ${response.status}`);
  }
  return newsResponse.parse(await response.json()).articles;
}

export function buildLiveWebSocketUrl(): string {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/v1/live`;
}

export function encodeLiveBinaryFrame(
  kind: 1 | 2,
  capturedAtMs: number,
  payload: Uint8Array,
): ArrayBuffer {
  const frame = new ArrayBuffer(9 + payload.byteLength);
  const view = new DataView(frame);
  view.setUint8(0, kind);
  const safeTimestamp = Math.max(0, Math.floor(capturedAtMs));
  view.setBigUint64(1, BigInt(safeTimestamp), false);
  new Uint8Array(frame, 9).set(payload);
  return frame;
}

export function parseLiveDisplayMessage(raw: string): LiveDisplayMessage {
  return liveDisplayMessageSchema.parse(JSON.parse(raw));
}
