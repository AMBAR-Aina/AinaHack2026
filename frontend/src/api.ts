import { useQuery } from "@tanstack/react-query";
import { z } from "zod";

const healthResponse = z.object({ status: z.literal("ok") });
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

export type Health = z.infer<typeof healthResponse>;
export type FactCheck = z.infer<typeof factCheckResponse>;

async function fetchHealth(): Promise<Health> {
  const response = await fetch("/v1/health");
  if (!response.ok) {
    throw new Error(`GET /v1/health answered ${response.status}`);
  }
  return healthResponse.parse(await response.json());
}

export function useHealth() {
  return useQuery({ queryKey: ["health"], queryFn: fetchHealth });
}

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
