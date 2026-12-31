import type { Bundle, Plan, Subscription, TenantView, User } from "../api/schema";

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

export const BUNDLES: Bundle[] = [
  { name: "acme", builtin: false, templates: ["acme/card", "acme/quote"] },
  { name: "acme-events", builtin: false, templates: ["acme-events/card"] },
  { name: "acme-jobs", builtin: false, templates: ["acme-jobs/card", "acme-jobs/list"] },
  { name: "demo", builtin: true, templates: ["demo/card"] },
];
