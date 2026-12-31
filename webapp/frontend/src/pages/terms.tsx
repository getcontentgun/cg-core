import { useState } from "react";
import type { Agreement, Plan, Subscription } from "../api/schema";
import { EUROS, euros, type Period, parseEuros, price, priceOf, today } from "../lib/format";
import { scopeOf } from "../lib/plans";
import { Field, FieldGrid } from "../ui/field";
import { Section } from "../ui/layout";

const USUAL_PLAN = "corporate";

interface Terms {
  plan: string;
  period: Period;
  price: string;
  startsOn: string;
  freeMonths: string;
  endsOn: string;
}

/** What is agreed with a customer, as it is being typed. What nobody has typed yet follows the
 * plan: it is what was agreed on this plan before, or else what the catalog says. */
export function useTerms(plans: Plan[], before: Subscription | null = null) {
  const [typed, setTyped] = useState<Partial<Terms>>({});
  const wanted = typed.plan ?? before?.plan ?? USUAL_PLAN;
  const plan = plans.find(({ name }) => name === wanted) ?? (plans[0] as Plan);
  const period = typed.period ?? before?.period ?? "month";
  const kept = before?.plan === plan.name ? before : null;
  const usual = kept?.period === period ? kept.price_cents : priceOf(plan, period);
  const terms: Terms = {
    plan: plan.name,
    period,
    price: typed.price ?? euros(usual),
    startsOn: typed.startsOn ?? kept?.starts_on ?? today(),
    freeMonths: typed.freeMonths ?? String(kept?.free_months ?? 0),
    endsOn: typed.endsOn ?? kept?.ends_on ?? "",
  };
  const cents = parseEuros(terms.price);
  return {
    plan,
    terms,
    /** In words, for the line next to the button. */
    summary: `${plan.title}${cents === undefined ? "" : `, ${price(cents, period)}, zzgl. MwSt.`}`,
    change: (changes: Partial<Terms>) => setTyped((before) => ({ ...before, ...changes })),
    /** Only for a form that the browser has found valid. */
    agreement: (): Agreement => ({
      plan: plan.name,
      period,
      price_cents: cents ?? 0,
      starts_on: terms.startsOn,
      free_months: Number(terms.freeMonths),
      ends_on: terms.endsOn || null,
    }),
  };
}

interface TermsFieldsProps {
  plans: Plan[];
  terms: Terms;
  onChange: (changes: Partial<Terms>) => void;
  /** The end of a plan is only there to be changed later. */
  withEnd?: boolean;
}

export function TermsFields({ plans, terms, onChange, withEnd }: TermsFieldsProps) {
  const { period } = terms;
  return (
    <>
      <Section title="Plan">
        {/* biome-ignore lint/a11y/useSemanticElements: A fieldset would have to be styled back into a row. */}
        <div role="group" aria-label="Zahlweise" className="flex gap-7 border-b border-line">
          {(["month", "year"] as const).map((entry) => (
            <button
              key={entry}
              type="button"
              aria-pressed={entry === period}
              onClick={() => onChange({ period: entry, price: undefined })}
              className="min-h-11 border-b-2 border-transparent px-1 aria-pressed:border-accent aria-pressed:font-semibold"
            >
              {entry === "month" ? "Monatlich" : "Jährlich"}
            </button>
          ))}
        </div>
        <div role="radiogroup" aria-label="Plan" className="-mt-4.5">
          {plans.map((plan) => (
            <label
              key={plan.name}
              className="flex min-h-15 cursor-pointer items-center gap-3.5 border-b border-line py-1.5"
            >
              <input
                type="radio"
                name="plan"
                checked={plan.name === terms.plan}
                onChange={() => onChange({ plan: plan.name, price: undefined })}
                className="size-5 shrink-0 accent-accent"
              />
              <span className="grow">
                <span className="block font-medium">{plan.title}</span>{" "}
                <span className="block text-sm text-muted">{scopeOf(plan)}</span>
              </span>{" "}
              <span className="shrink-0">{price(priceOf(plan, period), period)}</span>
            </label>
          ))}
        </div>
      </Section>
      <Section title="Konditionen">
        <FieldGrid>
          <Field
            label="Beginn"
            type="date"
            required
            value={terms.startsOn}
            onChange={(event) => onChange({ startsOn: event.target.value })}
          />
          <Field
            label={`Preis im ${period === "month" ? "Monat" : "Jahr"}, netto in €`}
            inputMode="decimal"
            required
            pattern={EUROS}
            title="Zum Beispiel 149 oder 148,50"
            hint="Vom Plan übernommen. Hier trägst du einen Rabatt ein."
            value={terms.price}
            onChange={(event) => onChange({ price: event.target.value })}
          />
          <Field
            label="Gratismonate"
            type="number"
            min={0}
            max={120}
            required
            value={terms.freeMonths}
            onChange={(event) => onChange({ freeMonths: event.target.value })}
          />
          {withEnd && (
            <Field
              label="Ende (optional)"
              type="date"
              hint="Leer heißt, der Plan läuft weiter."
              min={terms.startsOn}
              value={terms.endsOn}
              onChange={(event) => onChange({ endsOn: event.target.value })}
            />
          )}
        </FieldGrid>
      </Section>
    </>
  );
}
