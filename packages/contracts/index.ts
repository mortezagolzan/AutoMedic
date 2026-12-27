import { z } from "zod";
import approved from "../../data/bulletin.json";
import calendar from "../../data/calendar.json";
import makes from "../../data/makes.json";
import registry from "../../visualization/component-registry.json";

// The page's security policy blocks generated code, so do not try it.
z.config({ jitless: true });

export const tool = "search_technical_bulletins";
export const revision = "2025-11-25";
export const id = z.uuid();
export const facts = z.strictObject({
  year: z.number().int().min(1900).max(2099).optional(),
  make: z.string().min(1).max(60).optional(),
  model: z.string().min(1).max(60).optional(),
  engine: z
    .string()
    .regex(/^\d\.\d L$/)
    .optional(),
  platform: z.enum(["AD", "ADA", "other"]).optional(),
  code: z
    .string()
    .regex(/^[PBCU]\d{4}$/)
    .optional(),
  topic: z
    .string()
    .regex(/^[a-z-]{2,20}$/)
    .optional(),
  system: z.enum(["brakes", "ignition", "all"]).optional(),
  recalls: z.boolean().optional(),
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
const recallPage =
  "https://wwwapps.tc.gc.ca/Saf-Sec-Sur/7/VRDB-BDRV/search-recherche/detail.aspx?lang=eng&rn=";
export const recall = z
  .strictObject({
    id: z.string().regex(/^TC-\d{7}$/),
    kind: z.literal("recall"),
    number: z.string().regex(/^\d{4}-\d{3}$/),
    market: z.literal("CA"),
    issued: z.iso.date(),
    system: z.enum(["brakes", "ignition", "other"]),
    component: z.string().min(1).max(60),
    text: z.string().min(1).max(4000),
    url: z.string(),
    year: z.number().int(),
    make: z.string().min(1).max(60),
    model: z.string().min(1).max(60),
    applicability: z.literal("model and year only"),
    vinCheckUrl: z.string().optional(),
  })
  .refine((r) => r.url === recallPage + r.id.slice(3))
  .refine((r) => {
    const make = makes.find((m) => m.name === r.make);
    return make && make.vinCheckUrl === r.vinCheckUrl;
  });
export type Recall = z.infer<typeof recall>;
export const results = z.strictObject({ bulletins: z.array(evidence).max(1) });
export const note = z.strictObject({
  title: z.string(),
  causes: z.array(z.string()).min(1).max(6),
  stop: z.string(),
});
type Part = keyof typeof registry;
type Assembly = (typeof registry)[Part]["assembly"];
export const component = z.enum(Object.keys(registry) as [Part, ...Part[]]);
export const scene = z
  .strictObject({
    assembly: z.enum(
      Object.values(registry).map((p) => p.assembly) as [
        Assembly,
        ...Assembly[],
      ],
    ),
    focus: component,
    name: z.string(),
    text: z.string(),
    highlight: z.array(component).max(3),
    illustrative: z.literal(true),
  })
  .refine((s) => {
    const known = registry[s.focus];
    return (
      known.assembly === s.assembly &&
      known.name === s.name &&
      known.text === s.text &&
      s.highlight.every((h) => registry[h].assembly === s.assembly)
    );
  });
export type Scene = z.infer<typeof scene>;
const stores = {
  RockAuto: "https://www.rockauto.com/en/catalog/",
  PartSource: "https://www.partsource.ca/search?q=",
  "Amazon.ca": "https://www.amazon.ca/s?k=",
};
const partName = z.string().regex(/^[a-z][a-z0-9 -]{1,39}$/);
// Only offers that can be compared reach the page. All of them are made up.
export const offer = z.strictObject({
  seller: z.string().regex(/^Demo Store [A-Z]$/),
  sku: z.string().regex(/^DEMO-\d{2}[A-Z]$/),
  grade: z.enum(["Economy", "Standard", "Premium"]),
  unit: z.string().max(40),
  currency: z.literal("CAD"),
  priceCents: z.number().int().positive(),
  // Missing when nobody knows it.
  shippingCents: z.number().int().min(0).optional(),
  condition: z.literal("new"),
  stock: z.literal("in"),
  fit: z.literal("verified"),
  demo: z.literal(true),
});
export const quotes = z.strictObject({
  car: z.string().max(130).optional(),
  quotes: z
    .array(
      z
        .strictObject({
          part: partName,
          unit: z.string().max(40).optional(),
          offers: z.array(offer).max(10),
          links: z
            .array(
              z
                .strictObject({
                  store: z.enum(
                    Object.keys(stores) as [
                      keyof typeof stores,
                      ...(keyof typeof stores)[],
                    ],
                  ),
                  url: z.string().max(300),
                })
                .refine((l) => l.url.startsWith(stores[l.store])),
            )
            .min(1)
            .max(3),
        })
        .refine((q) =>
          q.offers.every(
            (o, i) =>
              o.unit === q.unit &&
              (!i || q.offers[i - 1].priceCents <= o.priceCents),
          ),
        ),
    )
    .min(1)
    .max(3),
  demo: z.literal(true),
});
export type Quotes = z.infer<typeof quotes>;
const cityName = z.string().regex(/^\p{L}[\p{L}\p{N}_ .,'’-]{1,59}$/u);
export const shops = z.strictObject({
  city: cityName,
  measuredFrom: z.enum(["centre", "driver"]),
  shops: z
    .array(
      z.strictObject({
        id: z.string().regex(/^(node|way|relation)\/\d+$/),
        name: z.string().min(2).max(80),
        address: z.string().max(120).optional(),
        phone: z
          .string()
          .regex(/^\d{3}-\d{3}-\d{4}$/)
          .optional(),
        website: z
          .string()
          .regex(/^https?:\/\/\S+$/)
          .max(200)
          .optional(),
        km: z.number().min(0).max(50),
      }),
    )
    .max(6),
  dataDate: z.iso.date(),
  search: z
    .string()
    .max(400)
    .startsWith("https://www.google.com/maps/search/?api=1&query="),
});
export type Shops = z.infer<typeof shops>;
const shopId = z.string().regex(/^(?:node|way|relation)\/\d+$/);
const zone = z.enum(Object.values(calendar.zones));
const service = z.enum(calendar.services);
const day = z.string().regex(/^(?:any|\d{4}-\d{2}-\d{2})$/);
const visit = z.strictObject({
  day,
  shop: z.string().max(80).nullish(),
  service: service.nullish(),
});
const instant = z.number().int().positive();
/** Why a driver may visit a shop. */
export const services = calendar.services;
export const booking = z.strictObject({
  id,
  shop: shopId,
  name: z.string().max(80),
  city: z.string().max(60),
  zone,
  service,
  starts: instant,
  demo: z.literal(true),
});
export type Booking = z.infer<typeof booking>;
export const times = z.strictObject({
  city: cityName,
  zone,
  measuredFrom: z.enum(["centre", "driver"]),
  garages: z
    .array(
      z.strictObject({
        id: shopId,
        name: z.string().max(80),
        km: z.number().min(0).max(50),
        times: z.array(instant),
      }),
    )
    .min(1),
  picked: shopId.optional(),
  unlisted: z.string().max(80).optional(),
  yours: z.array(booking),
  day,
  service: service.optional(),
  demo: z.literal(true),
});
export type Times = z.infer<typeof times>;
const action = z.enum(["confirm", "cancel"]);
/** One step of a practice booking: exactly one of these is set. */
export const outcome = z.strictObject({
  fresh: z
    .strictObject({
      times: z.record(z.string(), z.array(instant)),
      yours: z.array(booking),
    })
    .optional(),
  review: z
    .strictObject({ token: z.string(), action, booking, expires: instant })
    .optional(),
  receipt: z
    .strictObject({
      action,
      booking,
      demo: z.literal(true),
    })
    .optional(),
  problem: z.enum(["taken", "expired", "limit", "unknown"]).optional(),
});
export type Outcome = z.infer<typeof outcome>;
export const step = z.strictObject({
  name: z.string().max(60),
  ms: z.number().int().min(0),
  result: z.string().max(80),
});
export const finding = z
  .strictObject({
    written: z
      .strictObject({
        reply: z.string(),
        question: z.string().nullable(),
        recalls: z.array(z.string()),
        danger: z.boolean(),
        show: z.array(component).max(4).default([]),
        missing: z.string().max(40).nullish(),
        prices: z.array(partName).max(3).default([]),
        shops: cityName.nullish(),
        book: visit.nullish(),
        model: z.string(),
      })
      .optional(),
    possibleCauses: z.array(
      z.strictObject({
        description: z.string(),
        sourceIds: z.array(z.literal(approved.id)).min(1),
      }),
    ),
    notes: z.array(z.string()).default([]),
    guidance: note.optional(),
    recalls: z.array(recall).max(40).default([]),
    unknowns: z.array(z.string()),
    mechanicQuestion: z.string(),
    componentIds: z.array(z.string()),
    prices: z.array(partName).max(3).default([]),
    shops: cityName.nullish(),
    book: visit.nullish(),
    steps: z.array(step).default([]),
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
  near: z
    .strictObject({
      lat: z.number().min(41).max(84),
      lon: z.number().min(-142).max(-52),
    })
    .optional(),
});
export const block = z.discriminatedUnion("type", [
  z.strictObject({ type: z.literal("text"), text: z.string() }),
  z.strictObject({ type: z.literal("question"), text: z.string() }),
  z.strictObject({ type: z.literal("source"), source: evidence }),
  z.strictObject({ type: z.literal("recall"), recall }),
  z.strictObject({ type: z.literal("note"), note }),
  z.strictObject({ type: z.literal("scene"), scene }),
  z.strictObject({ type: z.literal("offers"), offers: quotes }),
  z.strictObject({ type: z.literal("shops"), found: shops }),
  z.strictObject({ type: z.literal("booking"), times }),
]);
export const answer = z.strictObject({
  turnId: id,
  traceId: id,
  status: z.enum(["completed", "needs_input", "partial", "unavailable"]),
  urgency: z.enum(["urgent", "unknown"]),
  model: z.string().max(60).optional(),
  blocks: z.array(block).min(1),
  taskId: id.optional(),
  needs: z.literal("city").optional(),
  steps: z.array(step).default([]),
});
export type Answer = z.infer<typeof answer>;
export const draft = z.strictObject({ text: z.string().max(2000) });
