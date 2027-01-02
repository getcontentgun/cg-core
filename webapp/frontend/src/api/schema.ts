// Made by bin/types from the routes of the webapp. Do not edit it by hand.

export interface Account {
  company: string;
  users: User[];
  domains: string[];
  bundles: string[];
  plan: Plan | null;
  subscription: Subscription | null;
  billing: BillingAddress | null;
}

export interface Address {
  email: string;
}

export interface Agreement {
  plan: string;
  period: "month" | "year";
  price_cents: number;
  starts_on: string;
  free_months: number;
  ends_on?: string | null;
}

export interface Billing {
  company: string;
  addition: string;
  street: string;
  zip: string;
  city: string;
  country: string;
  vat_id: string;
  email: string;
}

export interface BillingAddress {
  company: string;
  addition: string;
  street: string;
  zip: string;
  city: string;
  country: string;
  vat_id: string;
  email: string;
  changed_at: number;
  changed_by: string;
}

export interface BrandView {
  name: string;
  title: string;
  revision: string;
  colors: Record<string, string>;
  templates: Template[];
  carousel: Carousel | null;
}

export interface Bundle {
  name: string;
  builtin: boolean;
  colors: Record<string, string>;
  templates: string[];
}

export interface Bundles {
  bundles: string[];
  default_template: string;
}

export interface Carousel {
  prompt: string | null;
  format: string;
  slides: string[];
}

export interface ChangedUser {
  email: string;
  new_email: string;
  name: string;
}

export interface Code {
  id: string;
  code: string;
}

export interface CodeSample {
  code: string;
  language: string | null;
  line_numbers: boolean;
  highlight_lines: number[];
}

export interface Company {
  company: string;
}

export interface FormerUser {
  email: string;
}

export interface Lock {
  locked: boolean;
}

export interface Me {
  email: string;
  name: string;
  is_admin: boolean;
  tenant: MyTenant | null;
  contact: string;
  help_video: string | null;
}

export interface MyTenant {
  name: string;
  company: string;
  role: string;
  plan: string | null;
  has_api: boolean;
  has_bundles: boolean;
}

export interface NewKey {
  tenant: TenantView;
  key: string | null;
}

export interface NewLink {
  tenant: TenantView;
  url: string;
  expires_at: number;
}

export interface NewTenant {
  name: string;
  company: string;
  owner_name: string;
  owner_email: string;
  agreement: Agreement;
  modules: ("publish" | "transcribe" | "api")[];
}

export interface NewUser {
  email: string;
  name: string;
}

export interface Payment {
  state: "none" | "trial" | "charging" | "paid" | "failed" | "invoice_problem" | "ended";
  day: string | null;
  problem: string | null;
}

export interface Plan {
  name: string;
  title: string;
  price_month_cents: number;
  price_year_cents: number;
  brands: number | null;
  users: number | null;
  renderings: number | null;
  transcribe: boolean;
  publish: boolean;
  api: boolean;
}

export interface Profile {
  name: string;
}

export interface StartedLogin {
  id: string;
  reference: string;
}

export interface Subscription {
  plan: string;
  period: "month" | "year";
  price_cents: number;
  starts_on: string;
  free_months: number;
  ends_on: string | null;
}

export interface Switch {
  on: boolean;
}

export interface Template {
  id: string;
  name: string;
  description: string;
  formats: string[];
  fields: string[];
  required: string[];
  defaults: Record<string, string>;
  icons: string[];
  accepts_image: boolean;
  accepts_icon: boolean;
  has_fallback_image: boolean;
  wants_photo: boolean;
  is_video: boolean;
  themes: string[];
  samples: Record<string, string>;
  code_sample: CodeSample | null;
}

export interface TenantView {
  name: string;
  company: string;
  status: "active" | "locked" | "no bundle";
  modules: ("publish" | "transcribe" | "api")[];
  bundles: string[];
  default_template: string | null;
  users: User[];
  domains: string[];
  has_key: boolean;
  subscription: Subscription | null;
  billing: BillingAddress | null;
  payment: Payment | null;
}

export interface User {
  email: string;
  name: string;
  role: string;
  created_at: number;
}

export interface Routes {
  "POST /api/login": { path: undefined; body: Address; answer: StartedLogin };
  "POST /api/login/code": { path: undefined; body: Code; answer: Me };
  "POST /api/logout": { path: undefined; body: undefined; answer: Record<string, boolean> };
  "GET /api/me": { path: undefined; body: undefined; answer: Me };
  "PUT /api/me": { path: undefined; body: Profile; answer: Me };
  "GET /api/account": { path: undefined; body: undefined; answer: Account };
  "PUT /api/account/billing": { path: undefined; body: Billing; answer: Account };
  "GET /api/templates": { path: undefined; body: undefined; answer: BrandView[] };
  "GET /api/tenants/{name}/templates": { path: { name: string }; body: undefined; answer: BrandView[] };
  "GET /api/plans": { path: undefined; body: undefined; answer: Plan[] };
  "GET /api/tenants": { path: undefined; body: undefined; answer: TenantView[] };
  "POST /api/tenants": { path: undefined; body: NewTenant; answer: NewKey };
  "GET /api/tenants/{name}": { path: { name: string }; body: undefined; answer: TenantView };
  "PUT /api/tenants/{name}/company": { path: { name: string }; body: Company; answer: TenantView };
  "GET /api/tenants/{name}/bundles": { path: { name: string }; body: undefined; answer: Bundle[] };
  "PUT /api/tenants/{name}/bundles": { path: { name: string }; body: Bundles; answer: TenantView };
  "PUT /api/tenants/{name}/modules/{module}": { path: { name: string; module: "publish" | "transcribe" | "api" }; body: Switch; answer: TenantView };
  "PUT /api/tenants/{name}/lock": { path: { name: string }; body: Lock; answer: TenantView };
  "POST /api/tenants/{name}/key": { path: { name: string }; body: undefined; answer: NewKey };
  "POST /api/tenants/{name}/users": { path: { name: string }; body: NewUser; answer: TenantView };
  "POST /api/tenants/{name}/users/change": { path: { name: string }; body: ChangedUser; answer: TenantView };
  "POST /api/tenants/{name}/users/remove": { path: { name: string }; body: FormerUser; answer: TenantView };
  "PUT /api/tenants/{name}/plan": { path: { name: string }; body: Agreement; answer: TenantView };
  "PUT /api/tenants/{name}/billing": { path: { name: string }; body: Billing; answer: TenantView };
  "POST /api/tenants/{name}/checkout": { path: { name: string }; body: undefined; answer: NewLink };
}
