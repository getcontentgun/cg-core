import type { Plan, TenantView } from "../api/schema";
import { count, number } from "./format";

export type Module = TenantView["modules"][number];

export const MODULES: { name: Module; title: string; purpose: string }[] = [
  { name: "publish", title: "Publish", purpose: "Posts veröffentlichen und planen." },
  { name: "transcribe", title: "Transcribe", purpose: "Aufnahmen in Text umwandeln." },
  { name: "api", title: "API", purpose: "Eigener API-Key für Workflows." },
];

/** Whether a module is on although the plan has it off, or the other way round. */
export const differs = (plan: Plan | undefined, module: Module, on: boolean) =>
  plan !== undefined && plan[module] !== on;

export function scopeOf(plan: Plan): string {
  const { brands, users, renderings } = plan;
  return [
    brands === null ? "Unbegrenzt Marken" : count(brands, "Marke", "Marken"),
    users === null ? "unbegrenzt User" : `${number(users)} User`,
    renderings === null ? "unbegrenzt Renderings" : count(renderings, "Rendering", "Renderings"),
  ].join(", ");
}

/** What the website says about the plans and the database does not know. */
export const TEMPLATES: Record<string, string> = {
  creative: "Alle Standard-Templates",
  corporate: "5 Custom-Templates",
  agency: "Beliebig viele Templates",
};

const GENERAL = [
  { name: "Karten und Karussells", detail: "Als PNG, Karussells auch als PDF" },
  { name: "MCP-Connector", detail: "Für Claude und ChatGPT" },
];
const BY_MODULE: Record<Module, { name: string; detail: string }[]> = {
  publish: [
    { name: "Direkt veröffentlichen", detail: "Sofort oder geplant" },
    { name: "Zahlen deiner Posts", detail: "Aufrufe, Likes, Kommentare und mehr" },
    { name: "Kalender-Abo", detail: "Geplante Posts in deinem Kalender" },
  ],
  api: [{ name: "API", detail: "Für deine Workflows, zum Beispiel in n8n" }],
  transcribe: [{ name: "Transkription", detail: "Aufnahmen bis fünf Stunden" }],
};
const POSTIZ = { name: "Postiz-Anbindung", detail: "Für Teams, die mit Postiz planen" };

export const includedIn = (plan: Plan) => [
  ...GENERAL,
  ...(["publish", "api", "transcribe"] as const).flatMap((module) =>
    plan[module] ? BY_MODULE[module] : [],
  ),
  ...(plan.name === "agency" ? [POSTIZ] : []),
];

export const ON_REQUEST: Record<string, string> = {
  corporate: "Die Postiz-Anbindung gibt es bei Corporate auf Wunsch.",
};
