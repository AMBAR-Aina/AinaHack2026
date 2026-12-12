import { z } from "zod";
import rawCopy from "../../Brand/landing/copy.json";

const verdictSchema = z.enum(["fals", "enganyos", "cert", "context"]);
export type Verdict = z.infer<typeof verdictSchema>;

const sourceSchema = z.object({ title: z.string(), meta: z.string() });
export type Source = z.infer<typeof sourceSchema>;

const footerLinkSchema = z.enum(["App", "Base de fets", "Com verifiquem"]);
export type FooterLink = z.infer<typeof footerLinkSchema>;

const landingCopySchema = z.object({
  nav: z.object({ links: z.array(z.string()).length(2), cta: z.string() }),
  stores: z.tuple([z.string(), z.string()]),
  testflight: z.string(),
  hero: z.object({
    headline: z.string(),
    slogan: z.string(),
    sub: z.string(),
    secondaryCta: z.string(),
    claimCards: z
      .array(
        z.object({
          verdict: verdictSchema,
          label: z.string(),
          before: z.string(),
          flagged: z.string(),
          after: z.string(),
          rotationDeg: z.number(),
        }),
      )
      .length(3),
  }),
  stats: z.array(
    z.object({
      value: z.string(),
      label: z.string(),
      accent: z.boolean().default(false),
    }),
  ),
  howItWorks: z.object({
    eyebrow: z.string(),
    title: z.string(),
    steps: z
      .array(
        z.object({ number: z.string(), title: z.string(), text: z.string() }),
      )
      .length(3),
  }),
  verdicts: z.object({
    eyebrow: z.string(),
    title: z.string(),
    text: z.string(),
    banners: z.array(
      z.object({ verdict: verdictSchema, title: z.string(), text: z.string() }),
    ),
  }),
  factBase: z.object({
    eyebrow: z.string(),
    title: z.string(),
    base: z.object({
      title: z.string(),
      text: z.string(),
      sources: z.array(sourceSchema),
    }),
    search: z.object({
      title: z.string(),
      text: z.string(),
      placeholder: z.string(),
      button: z.string(),
      result: z.object({
        verdict: verdictSchema,
        meta: z.string(),
        text: z.string(),
      }),
    }),
  }),
  faq: z.object({
    eyebrow: z.string(),
    title: z.string(),
    text: z.string(),
    items: z.array(
      z.object({
        question: z.string(),
        answer: z.string().nullable(),
        open: z.boolean().default(false),
      }),
    ),
  }),
  finalCta: z.object({ title: z.string() }),
  footer: z.object({
    tagline: z.string(),
    columns: z.array(
      z.object({ title: z.string(), links: z.array(footerLinkSchema) }),
    ),
    copyright: z.string(),
  }),
});

export const copy = landingCopySchema.parse(rawCopy);
