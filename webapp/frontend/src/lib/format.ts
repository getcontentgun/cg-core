import type { Plan, Subscription } from "../api/schema";

export type Period = Subscription["period"];

const NUMBER = new Intl.NumberFormat("de-DE");
const DAY = new Intl.DateTimeFormat("de-DE", { dateStyle: "long", timeZone: "UTC" });
const MONTH = new Intl.DateTimeFormat("de-DE", { month: "long", year: "numeric", timeZone: "UTC" });
const TIME = new Intl.DateTimeFormat("de-DE", {
  dateStyle: "long",
  timeStyle: "short",
  timeZone: "Europe/Berlin",
});
const LIST = new Intl.ListFormat("de", { type: "conjunction" });
const WORDS = "zwei drei vier fünf sechs sieben acht neun zehn elf zwölf".split(" ");

export const number = (value: number) => NUMBER.format(value);

export const count = (value: number, one: string, many: string) =>
  `${number(value)} ${value === 1 ? one : many}`;

/** Several words as they stand in a sentence: 4:5, 1:1 und 9:16. */
export const listed = (words: string[]) => LIST.format(words);

/** A number from two on as it stands in a sentence. */
export const numberWord = (value: number) => WORDS[value - 2] ?? number(value);

/** Cents as somebody types euros: 149 or 148,50. */
export function euros(cents: number): string {
  const digits = cents % 100 ? 2 : 0;
  return (cents / 100).toLocaleString("de-DE", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** What parseEuros() takes, for the pattern of a field. */
export const EUROS = String.raw`(\d+|\d{1,3}(\.\d{3})+)(,\d{1,2})?`;

export function parseEuros(text: string): number | undefined {
  const typed = text.trim();
  if (!new RegExp(`^${EUROS}$`).test(typed)) {
    return undefined;
  }
  return Math.round(Number(typed.replaceAll(".", "").replace(",", ".")) * 100);
}

export const price = (cents: number, period: Period) =>
  `${euros(cents)}\u00a0€ im ${period === "month" ? "Monat" : "Jahr"}`;

export const priceOf = (plan: Plan, period: Period) =>
  period === "month" ? plan.price_month_cents : plan.price_year_cents;

/** Today where the customers are, as YYYY-MM-DD, which is how Swedish writes a day. */
export const today = () =>
  new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin", dateStyle: "short" });

export const longDay = (day: string) => DAY.format(new Date(day));

/** A time in seconds as a day with the hour, where the customers are. */
export const timeOf = (seconds: number) => TIME.format(new Date(seconds * 1000));

const longMonth = (day: string) => MONTH.format(new Date(day));

function monthsLater(day: string, months: number): string {
  const date = new Date(day);
  date.setUTCMonth(date.getUTCMonth() + months);
  return date.toISOString().slice(0, 10);
}

/** What there is to know about a price today, in a few words. */
export function termsOf(agreed: Subscription, on = today()): string {
  if (agreed.ends_on) {
    return `${agreed.ends_on < on ? "beendet" : "endet"} am ${longDay(agreed.ends_on)}`;
  }
  if (agreed.starts_on > on) {
    return `ab ${longDay(agreed.starts_on)}`;
  }
  if (monthsLater(agreed.starts_on, agreed.free_months) > on) {
    return agreed.free_months === 1
      ? "erster Monat gratis"
      : `erste ${number(agreed.free_months)} Monate gratis`;
  }
  return `seit ${longMonth(agreed.starts_on)}`;
}
