import type {
  Account,
  BrandView,
  Bundle,
  Me,
  Plan,
  Subscription,
  Template,
  TenantView,
  User,
} from "../api/schema";

export const PLANS: Plan[] = [
  {
    name: "creative",
    title: "Creative",
    price_month_cents: 2900,
    price_year_cents: 29000,
    brands: 1,
    users: 1,
    renderings: 300,
    transcribe: false,
    publish: true,
    api: false,
  },
  {
    name: "corporate",
    title: "Corporate",
    price_month_cents: 14900,
    price_year_cents: 149000,
    brands: 3,
    users: 5,
    renderings: 2000,
    transcribe: true,
    publish: true,
    api: true,
  },
  {
    name: "agency",
    title: "Agency",
    price_month_cents: 29900,
    price_year_cents: 299000,
    brands: null,
    users: 10,
    renderings: 10000,
    transcribe: true,
    publish: true,
    api: true,
  },
];

export const user = (email: string, name = ""): User => ({
  email,
  name,
  role: "owner",
  created_at: 1798100000,
});

export const agreed = (changes: Partial<Subscription> = {}): Subscription => ({
  plan: "corporate",
  period: "month",
  price_cents: 14900,
  starts_on: "2026-12-01",
  free_months: 0,
  ends_on: null,
  ...changes,
});

export const ACME: TenantView = {
  name: "acme",
  company: "Acme GmbH",
  status: "active",
  modules: ["api", "publish", "transcribe"],
  bundles: ["acme", "acme-events"],
  default_template: "acme/card",
  users: [user("maria@acme.example", "Maria Beispiel"), user("jonas@acme.example")],
  domains: ["acme.example"],
  has_key: true,
  subscription: agreed(),
  billing: null,
  payment: null,
};

/** As an import leaves a tenant: no company, no plan and no names. */
export const STUDIO: TenantView = {
  ...ACME,
  name: "studio",
  company: "",
  bundles: ["studio"],
  default_template: "studio/card",
  users: [user("team@studio.example")],
  domains: [],
  subscription: null,
};

const COLORS = { "color-background": "#0d1b2a", "color-accent": "#f2b33d" };

export const BUNDLES: Bundle[] = [
  { name: "acme", builtin: false, colors: COLORS, templates: ["acme/card", "acme/quote"] },
  { name: "acme-events", builtin: false, colors: {}, templates: ["acme-events/card"] },
  {
    name: "acme-jobs",
    builtin: false,
    colors: {},
    templates: ["acme-jobs/card", "acme-jobs/list"],
  },
  { name: "demo", builtin: true, colors: COLORS, templates: ["demo/card"] },
];

export const ADMIN: Me = {
  email: "admin@contentgun.example",
  name: "",
  is_admin: true,
  tenant: null,
  contact: "hello@contentgun.example",
  help_video: null,
};

export const MARIA: Me = {
  ...ADMIN,
  email: "maria@acme.example",
  name: "Maria Beispiel",
  is_admin: false,
  tenant: {
    name: "acme",
    company: "Acme GmbH",
    role: "owner",
    plan: "Corporate",
    has_api: true,
    has_bundles: true,
  },
};

export const ACCOUNT: Account = {
  company: ACME.company,
  users: ACME.users,
  domains: ACME.domains,
  bundles: ACME.bundles,
  plan: PLANS[1] ?? null,
  subscription: ACME.subscription,
  billing: null,
};

export const template = (id: string, changes: Partial<Template> = {}): Template => ({
  id,
  name: id.split("/")[1] ?? id,
  description: "Card with a large headline.",
  formats: ["4:5", "1:1"],
  fields: ["headline", "subline", "handle"],
  required: ["headline"],
  defaults: { subline: "", handle: "" },
  icons: [],
  accepts_image: false,
  accepts_icon: false,
  has_fallback_image: false,
  wants_photo: false,
  is_video: false,
  themes: [],
  samples: {
    headline: "Gute Vorlagen sparen Stunden.",
    subline: "Text rein, fertige Karte raus.",
    handle: "@acme",
  },
  code_sample: null,
  ...changes,
});

export const QUOTE = template("acme/quote", {
  formats: ["4:5", "1:1"],
  fields: ["headline", "quote", "author", "role", "handle", "pagination"],
  required: ["quote"],
  accepts_image: true,
  samples: {
    headline: "Vier Stunden pro Woche gespart",
    quote: "Kein Beitrag geht mehr in die dritte Runde.",
    author: "Maria Beispiel",
    role: "Leiterin Marketing",
    handle: "@acme",
    pagination: "1/5",
  },
});

export const VIDEO = template("acme/talking-head", {
  formats: ["9:16"],
  fields: ["title"],
  required: ["title"],
  is_video: true,
  samples: { title: "Gute Vorlagen sparen Zeit" },
});

export const brand = (name: string, changes: Partial<BrandView> = {}): BrandView => ({
  name,
  title: "",
  revision: "r1",
  colors: COLORS,
  templates: [
    template(`${name}/carousel-closing`),
    template(`${name}/carousel-cover`),
    { ...QUOTE, id: `${name}/quote` },
    template(`${name}/card`, { formats: ["4:5"] }),
  ],
  carousel: {
    prompt: "Erstelle mit ContentGun ein Karussell mit 2 Folien.\nGib es mir auch als PDF.",
    format: "1:1",
    slides: ["Drei Gewohnheiten", "Klein anfangen"],
  },
  ...changes,
});
