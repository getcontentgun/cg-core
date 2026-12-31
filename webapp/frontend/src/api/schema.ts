// Made by bin/types from the routes of the webapp. Do not edit it by hand.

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

export interface Bundle {
  name: string;
  builtin: boolean;
  templates: string[];
}

export interface Bundles {
  bundles: string[];
  default_template: string;
}

export interface Code {
  id: string;
  code: string;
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
}

export interface NewKey {
  tenant: TenantView;
  key: string | null;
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
  "POST /api/tenants/{name}/users/remove": { path: { name: string }; body: FormerUser; answer: TenantView };
  "PUT /api/tenants/{name}/plan": { path: { name: string }; body: Agreement; answer: TenantView };
  "PUT /api/tenants/{name}/billing": { path: { name: string }; body: Billing; answer: TenantView };
}
