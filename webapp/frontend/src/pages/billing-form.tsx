import type { SubmitEvent } from "react";
import { explain, fieldOf } from "../api/explain";
import type { Billing, BillingAddress } from "../api/schema";
import { COUNTRIES, GERMANY } from "../lib/countries";
import { Button } from "../ui/button";
import { Field, Select } from "../ui/field";
import { Problem, Saved } from "../ui/layout";
import { useSaved } from "../ui/moment";

const FIELDS: { name: keyof Billing; label: string; width: string; optional?: true }[] = [
  { name: "company", label: "Firma", width: "col-span-6" },
  { name: "addition", label: "Zusatz (optional)", width: "col-span-6", optional: true },
  { name: "street", label: "Straße und Hausnummer", width: "col-span-6" },
  { name: "zip", label: "PLZ", width: "col-span-2" },
  { name: "city", label: "Ort", width: "col-span-4" },
  { name: "country", label: "Land", width: "col-span-6 sm:col-span-3" },
  {
    name: "vat_id",
    label: "USt-IdNr. (optional)",
    width: "col-span-6 sm:col-span-3",
    optional: true,
  },
  { name: "email", label: "E-Mail für Rechnungen", width: "col-span-6" },
];

interface BillingFormProps {
  billing: BillingAddress | null;
  /** Stands there as long as there is no address. */
  company: string;
  busy: boolean;
  problem: unknown;
  /** Stores the address. False if that has failed. */
  onSave: (address: Billing) => Promise<boolean>;
}

/** The billing address of a customer, for the admin and for its owner. */
export function BillingForm({ billing, company, busy, problem, onSave }: BillingFormProps) {
  const [saved, setSaved] = useSaved();
  const first: Partial<Billing> = billing ?? { company, country: GERMANY };
  const wrong = fieldOf(problem);

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget);
    setSaved(false);
    const address = Object.fromEntries(
      FIELDS.map(({ name }) => [name, String(typed.get(name))]),
    ) as unknown as Billing;
    setSaved(await onSave(address));
  }

  return (
    <form
      className="flex max-w-180 flex-col gap-8"
      onSubmit={submit}
      onChange={() => setSaved(false)}
    >
      <div>
        <h2 className="text-lg font-semibold">Rechnungsadresse</h2>
        <p className="mt-1 text-soft">
          {billing
            ? "Sie steht auf allen Rechnungen ab der nächsten."
            : "Noch ist keine gespeichert."}
        </p>
      </div>
      <div className="grid grid-cols-6 gap-x-4 gap-y-5">
        {FIELDS.map(({ name, label, width, optional }) =>
          name === "country" ? (
            <Select
              key={name}
              label={label}
              name={name}
              required
              defaultValue={first.country}
              className={width}
            >
              {COUNTRIES.every(({ code }) => code !== first.country) && (
                <option value="">Bitte wählen</option>
              )}
              {COUNTRIES.map(({ code, name }) => (
                <option key={code} value={code}>
                  {name}
                </option>
              ))}
            </Select>
          ) : (
            <Field
              key={name}
              label={label}
              name={name}
              type={name === "email" ? "email" : "text"}
              required={!optional}
              maxLength={name === "email" ? 254 : 200}
              defaultValue={first[name] ?? ""}
              className={width}
              error={wrong === name ? explain(problem).text : undefined}
            />
          ),
        )}
      </div>
      {!wrong && <Problem error={problem} />}
      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" look="dark" busy={busy}>
          Speichern
        </Button>
        <Saved shown={saved} />
      </div>
    </form>
  );
}
