import type { Template } from "../api/schema";

const CONNECTOR = "https://mcp.contentgun.de/mcp";
const FILES = "files.contentgun.de";
const API = "https://api.contentgun.de/v1/render";

/** The parts of the help, by the end of their address. */
export const TOPICS = {
  setup: "Einrichten",
  chat: "Im Chat",
  carousel: "Karussell",
  api: "API und n8n",
};
export type Topic = keyof typeof TOPICS;

interface Setup {
  /** The plan at Anthropic. What there is to do depends on it. */
  plan: string;
  lead: string;
  steps: { title: string; text: string; copy?: string }[];
}

const SIGN_IN = "mit deiner E-Mail-Adresse. Der Code kommt per Mail.";

export const SETUPS = {
  team: {
    plan: "Claude Team",
    lead: "Die ersten beiden Schritte erledigt einmal für alle jemand mit Admin-Rechten in eurem Team.",
    steps: [
      {
        title: "Connector hinzufügen",
        text: "Organization settings › Connectors › Add › Custom › Web. Name ContentGun, dazu diese URL:",
        copy: CONNECTOR,
      },
      {
        title: "Bilder aus dem Chat erlauben",
        text: "Organization settings › Capabilities › Additional allowed domains:",
        copy: FILES,
      },
      {
        title: "Anmelden",
        text: `Customize › Connectors › ContentGun › Connect, ${SIGN_IN}`,
      },
    ],
  },
  personal: {
    plan: "Claude Pro oder Max",
    lead: "Du richtest alles einmal selbst in deinem Konto ein.",
    steps: [
      {
        title: "Connector hinzufügen",
        text: "Customize › Connectors › + Add › Add custom connector. Name ContentGun, dazu diese URL:",
        copy: CONNECTOR,
      },
      {
        title: "Anmelden",
        text: `Gleich danach oder unter Customize › Connectors › ContentGun › Connect, ${SIGN_IN}`,
      },
      {
        title: "Bilder aus dem Chat erlauben",
        text: "Settings › Capabilities › Additional allowed domains:",
        copy: FILES,
      },
    ],
  },
} satisfies Record<string, Setup>;

export const EXAMPLES = [
  "Zeig mir meine ContentGun-Vorlagen.",
  "Erstelle mit ContentGun eine Karte: „Gute Vorlagen sparen jede Woche Stunden.“",
  "Leg dieses Foto mit ContentGun auf eine Karte mit Bild und schreib eine passende Überschrift dazu.",
  "Mach die Überschrift kürzer und erstelle die Karte neu.",
];

/** A command for the terminal that makes a card, with no more than what the template needs. */
export function commandOf({ id, required, samples }: Template): string {
  const fields = [["template", id], ...required.map((field) => [field, samples[field] ?? ""])];
  const body = fields.map(([name, value]) => `"${name}": ${JSON.stringify(value)}`).join(", ");
  return [
    `curl ${API}`,
    '-H "Authorization: Bearer $CONTENTGUN_KEY"',
    '-H "Content-Type: application/json"',
    `-d '{${body.replaceAll("'", String.raw`'\''`)}}'`,
    "-o karte.png",
  ].join(" \\\n  ");
}
