import { type SubmitEvent, useState } from "react";
import { call } from "../../api/client";
import { explain, fieldOf } from "../../api/explain";
import type { Billing as Address } from "../../api/schema";
import { Button } from "../../ui/button";
import { Field } from "../../ui/field";
import { Problem, Saved } from "../../ui/layout";
import { useCustomer } from "./customer";

const FIELDS: { name: keyof Address; label: string; width: string; optional?: true }[] = [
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

export function Billing() {
  const { tenant, running, make, problemOf } = useCustomer();
  const [saved, setSaved] = useState(false);
  const { billing } = tenant;
  const first: Partial<Address> = billing ?? { company: tenant.company, country: "Deutschland" };
  const problem = problemOf("billing");
  const wrong = fieldOf(problem) && explain(problem).text;

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget);
    const body = Object.fromEntries(
      FIELDS.map(({ name }) => [name, String(typed.get(name))]),
    ) as unknown as Address;
    const given = { path: { name: tenant.name }, body };
    setSaved(await make("billing", () => call("PUT /api/tenants/{name}/billing", given)));
  }

  return (
    <form className="flex flex-col gap-8" onSubmit={submit} onChange={() => setSaved(false)}>
      <div>
        <h2 className="text-lg font-semibold">Rechnungsadresse</h2>
        <p className="mt-1 text-soft">
          {billing
            ? "Sie steht auf allen Rechnungen ab der nächsten."
            : "Noch ist keine gespeichert."}
        </p>
      </div>
      <div className="grid grid-cols-6 gap-x-4 gap-y-5">
        {FIELDS.map(({ name, label, width, optional }) => (
          <Field
            key={name}
            label={label}
            name={name}
            type={name === "email" ? "email" : "text"}
            required={!optional}
            maxLength={name === "email" ? 254 : 200}
            defaultValue={first[name] ?? ""}
            className={width}
            error={name === "email" ? wrong : undefined}
          />
        ))}
      </div>
      {!wrong && <Problem error={problem} />}
      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" look="dark" busy={running === "billing"}>
          Speichern
        </Button>
        {saved && <Saved />}
      </div>
    </form>
  );
}
