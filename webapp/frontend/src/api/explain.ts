import { count } from "../lib/format";
import { ApiError } from "./client";

type Details = Record<string, unknown>;

const SENTENCES: Record<string, string | ((details: Details) => string)> = {
  offline: "ContentGun ist gerade nicht erreichbar. Versuch es gleich noch einmal.",
  busy: "Gerade läuft eine andere Änderung. Versuch es gleich noch einmal.",
  invalid_code: ({ attempts_left }) =>
    `Der Code stimmt nicht. Noch ${count(Number(attempts_left), "Versuch", "Versuche")}.`,
  login_expired: "Diese Anmeldung ist abgelaufen. Fang noch einmal an.",
  login_locked: "Zu viele falsche Codes. Fang noch einmal an.",
  invalid_email: "Das ist keine gültige E-Mail-Adresse.",
  email_taken: ({ tenant }) => `Diese Adresse gehört schon zum Kunden ${tenant}.`,
  invalid_name:
    "Erlaubt sind Kleinbuchstaben, Ziffern und Bindestriche. Vorn steht ein Buchstabe oder eine Ziffer.",
  name_taken: "Dieses Kürzel ist schon vergeben.",
  invalid_day: "Das ist kein gültiges Datum.",
  invalid_end: "Das Ende liegt vor dem Beginn.",
  unknown_tenant: "Diesen Kunden gibt es nicht.",
  unknown_user: "Dieser User ist nicht mehr eingetragen.",
  no_templates: "Die Templates lassen sich gerade nicht laden. Versuch es gleich noch einmal.",
  billing_incomplete: "Trag zuerst die ganze Rechnungsadresse ein.",
  invalid_address: "Diese Adresse gibt es so nicht. Prüf PLZ, Ort und Land.",
  invalid_vat_id: "Das ist keine gültige USt-IdNr.",
  vat_id_missing: "In einem anderen Land der EU geht es nicht ohne USt-IdNr.",
  no_price: "Der Plan kostet nichts, dafür gibt es keinen Zahlungslink.",
  ends_before: "Der Plan endet vor der ersten Abbuchung.",
  pays_already: "Der Kunde zahlt schon. Lade die Seite neu.",
  no_stripe: "Das hat gerade nicht geklappt. Versuch es gleich noch einmal.",
  user_limit: ({ limit }) =>
    `Im Plan ${limit === 1 ? "ist" : "sind"} ${limit} User enthalten. Für mehr änderst du zuerst den Plan.`,
};

/** What stands before the words of the service, where those say what has happened. */
const LEADS: Record<string, string> = {
  not_made: "Die Änderung ist nicht gespeichert.",
  no_bundles: "Die Bundles lassen sich gerade nicht laden.",
  stripe_refused: "Stripe nimmt das nicht an.",
};

/** An error in German, and in the words of the service where there is no German for it. */
export function explain(error: unknown): { text: string; said?: string } {
  const { code = "", details } = error instanceof ApiError ? error : { details: {} };
  const sentence = SENTENCES[code];
  if (sentence) {
    return { text: typeof sentence === "string" ? sentence : sentence(details) };
  }
  const said = error instanceof Error ? error.message : String(error);
  return { text: LEADS[code] ?? "Das hat nicht geklappt.", said };
}

const FIELDS: Record<string, string> = {
  invalid_code: "code",
  invalid_email: "email",
  email_taken: "email",
  invalid_name: "name",
  name_taken: "name",
  invalid_vat_id: "vat_id",
  vat_id_missing: "vat_id",
};

/** The field that an error is about, if it is about one. */
export function fieldOf(error: unknown): string | undefined {
  return error instanceof ApiError ? FIELDS[error.code ?? ""] : undefined;
}
