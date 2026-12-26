import { z } from "zod";
import approved from "../../data/bulletin.json";

export const tool = "search_technical_bulletins";
export const revision = "2025-11-25";
export const id = z.uuid();
export const facts = z.strictObject({
  year: z.number().int().min(1900).max(2099).optional(),
  make: z.enum(["Hyundai", "other"]).optional(),
  model: z.enum(["Elantra", "other"]).optional(),
  engine: z
    .string()
    .regex(/^\d\.\d L$/)
    .optional(),
  platform: z.enum(["AD", "ADA", "other"]).optional(),
  code: z
    .string()
    .regex(/^[PBCU]\d{4}$/)
    .optional(),
});
export type Facts = z.infer<typeof facts>;
export const query = facts.extend({
  year: z.number().int().min(1900).max(2099),
  make: z.literal("Hyundai"),
  model: z.literal("Elantra"),
  code: z.string().regex(/^P\d{4}$/),
});
export const evidence = z.strictObject({
  id: z.literal(approved.id),
  kind: z.literal("bulletin"),
  title: z.literal(approved.title),
  url: z.literal(approved.url),
  page: z.literal(1),
  issued: z.literal(approved.issued),
  observedAt: z.iso.date(),
  market: z.literal("US"),
  applicability: z.literal("conditional"),
  summary: z.literal(approved.summary),
  vehicle: z.strictObject({
    year: z.literal(2017),
    make: z.literal("Hyundai"),
    model: z.literal("Elantra"),
    engine: z.literal("2.0 L"),
    platforms: z.tuple([z.literal("AD"), z.literal("ADA")]),
  }),
  codes: z.array(z.string().regex(/^P030[0-4]$/)),
  limits: z.array(z.string()),
  usage: z.string(),
});
export type Evidence = z.infer<typeof evidence>;
export const results = z.strictObject({ bulletins: z.array(evidence).max(1) });
export const finding = z
  .strictObject({
    possibleCauses: z.array(
      z.strictObject({
        description: z.string(),
        sourceIds: z.array(z.literal(approved.id)).min(1),
      }),
    ),
    unknowns: z.array(z.string()),
    mechanicQuestion: z.string(),
    componentIds: z.array(z.string()),
    sources: z.array(evidence).max(1),
  })
  .refine((f) =>
    f.possibleCauses.every((c) =>
      c.sourceIds.every((s) => f.sources.some((e) => e.id === s)),
    ),
  );
export type Finding = z.infer<typeof finding>;
export const turn = z.strictObject({
  turnId: id,
  text: z.string().trim().min(1).max(1000),
  locale: z.literal("en-CA"),
  city: z.string().max(80).optional(),
});
export const block = z.discriminatedUnion("type", [
  z.strictObject({ type: z.literal("text"), text: z.string() }),
  z.strictObject({ type: z.literal("question"), text: z.string() }),
  z.strictObject({ type: z.literal("source"), source: evidence }),
]);
export const answer = z.strictObject({
  turnId: id,
  traceId: id,
  status: z.enum(["completed", "needs_input", "partial", "unavailable"]),
  urgency: z.enum(["urgent", "unknown"]),
  blocks: z.array(block).min(1),
  taskId: id.optional(),
});
export type Answer = z.infer<typeof answer>;
