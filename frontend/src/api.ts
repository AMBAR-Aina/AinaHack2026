import { z } from "zod";

const factCheckResponse = z.object({
  claims: z.array(
    z.object({
      text: z.string(),
      verdict: z.enum(["green", "amber", "red"]),
      reason: z.string(),
      suggested_rewrite: z.string(),
      sources: z.array(z.object({ title: z.string(), url: z.httpUrl() })),
    }),
  ),
});

export type FactCheck = z.infer<typeof factCheckResponse>;

export async function createFactCheck(text: string): Promise<FactCheck> {
  const response = await fetch("/v1/fact-checks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!response.ok) {
    throw new Error(`POST /v1/fact-checks answered ${response.status}`);
  }
  return factCheckResponse.parse(await response.json());
}

export async function createAudioFactCheck(audio: Blob): Promise<FactCheck> {
  const body = new FormData();
  body.append("audio", audio, "recording");
  const response = await fetch("/v1/fact-checks/audio", {
    method: "POST",
    body,
  });
  if (!response.ok) {
    throw new Error(`POST /v1/fact-checks/audio answered ${response.status}`);
  }
  return factCheckResponse.parse(await response.json());
}
