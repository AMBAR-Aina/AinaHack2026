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

export type FactCheck = z.infer<typeof factCheckResponse>;
export type StoredFactCheck = z.infer<typeof storedFactCheckSchema>;
export type NewsArticle = z.infer<typeof newsArticleSchema>;
export type LiveDisplayMessage = z.infer<typeof liveDisplayMessageSchema>;

export async function createFactCheck(
  text: string,
  options: { engine: EngineKind } = { engine: "openai" },
): Promise<FactCheck> {
  const response = await fetch("/v1/fact-checks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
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
    body,
  });
  if (!response.ok) {
    throw new Error(`POST /v1/fact-checks/audio answered ${response.status}`);
  }
  return factCheckResponse.parse(await response.json());
}

export async function fetchRecentFactChecks(
  limit = 12,
): Promise<StoredFactCheck[]> {
  const response = await fetch(`/v1/fact-checks?limit=${limit}`);
  if (!response.ok) {
    throw new Error(`GET /v1/fact-checks answered ${response.status}`);
  }
  return factCheckHistoryResponse.parse(await response.json()).checks;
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
