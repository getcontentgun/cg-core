import { type ReactNode, type SubmitEvent, useState } from "react";
import { Link } from "react-router";
import { call } from "../../api/client";
import type { Plan } from "../../api/schema";
import { count, longDay, number, price, today } from "../../lib/format";
import { differs, includedIn, MODULES, ON_REQUEST, TEMPLATES } from "../../lib/plans";
import { Button } from "../../ui/button";
import { IncludedIcon } from "../../ui/icons";
import { Problem } from "../../ui/layout";
import { TermsFields, useTerms } from "../terms";
import { useCustomer } from "./customer";

export function PlanTab() {
  const { plan, forget } = useCustomer();
  const [editing, setEditing] = useState(false);
  if (editing) {
    return <PlanForm onDone={() => setEditing(false)} />;
  }
  const edit = () => {
    forget();
    setEditing(true);
  };
  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <div>
          <h2 className="text-lg font-semibold">Plan</h2>
          <p className="mt-3.5 font-display text-3xl font-medium">{plan?.title ?? "Kein Plan"}</p>
          <Price />
        </div>
        <Button onClick={edit}>{plan ? "Plan ändern" : "Plan eintragen"}</Button>
      </div>
      {plan && <PlanDetails plan={plan} />}
    </div>
  );
}

function Price() {
  const { subscription } = useCustomer().tenant;
  return subscription ? (
    <p className="mt-1.5 text-soft">
      {price(subscription.price_cents, subscription.period)}, zzgl. MwSt.
    </p>
  ) : (
    <p className="mt-1.5 text-soft">Was vereinbart ist, trägst du hier ein.</p>
  );
}

function Row({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap justify-between gap-x-6 gap-y-1 border-b border-line py-3">
      <dt>{title}</dt>
      <dd className="text-soft">{children}</dd>
    </div>
  );
}

const usedOf = (used: number, limit: number | null) =>
  limit === null
    ? `${number(used)}, unbegrenzt (Fair Use)`
    : `${number(used)} von ${number(limit)}`;

function PlanDetails({ plan }: { plan: Plan }) {
  const { tenant } = useCustomer();
  const { subscription, bundles, users, modules } = tenant;
  if (!subscription) {
    return null;
  }
  const { period, starts_on, free_months, ends_on } = subscription;
  const other = MODULES.some(({ name }) => differs(plan, name, modules.includes(name)));
  return (
    <>
      <dl className="-mt-3">
        <Row title={starts_on > today() ? "Ab" : "Seit"}>{longDay(starts_on)}</Row>
        {ends_on && (
          <Row title={ends_on < today() ? "Beendet am" : "Endet am"}>{longDay(ends_on)}</Row>
        )}
        <Row title="Zahlweise">
          {period === "month" ? "Monatlich, monatlich kündbar" : "Jährlich"}
        </Row>
        {free_months > 0 && (
          <Row title="Gratis">{count(free_months, "Monat", "Monate")} ab Beginn</Row>
        )}
        <Row title="Marken">{usedOf(bundles.length, plan.brands)}</Row>
        <Row title="User">{usedOf(users.length, plan.users)}</Row>
        {TEMPLATES[plan.name] && <Row title="Templates">{TEMPLATES[plan.name]}</Row>}
        <Row title="Renderings">
          {plan.renderings === null ? "Unbegrenzt" : `${number(plan.renderings)} im Monat`} (Fair
          Use)
        </Row>
      </dl>
      <section className="flex flex-col gap-4.5">
        <h3 className="text-[1rem] font-semibold">Im Plan enthalten</h3>
        <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(280px,100%),1fr))] gap-x-8 gap-y-4">
          {includedIn(plan).map(({ name, detail }) => (
            <li key={name} className="flex gap-3">
              <span className="text-accent">
                <IncludedIcon />
              </span>
              <span>
                <span className="block font-medium">{name}</span>
                <span className="block text-sm text-muted">{detail}</span>
              </span>
            </li>
          ))}
        </ul>
        {ON_REQUEST[plan.name] && <p className="text-soft">{ON_REQUEST[plan.name]}</p>}
        {other && (
          <p className="text-warning">
            Die Module weichen vom Plan ab. Umschalten kannst du sie unter{" "}
            <Link to="../setup">Technik</Link>.
          </p>
        )}
      </section>
    </>
  );
}

function PlanForm({ onDone }: { onDone: () => void }) {
  const { tenant, plans, running, make, problemOf } = useCustomer();
  const { terms, summary, change, agreement } = useTerms(plans, tenant.subscription);

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const given = { path: { name: tenant.name }, body: agreement() };
    if (await make("plan", () => call("PUT /api/tenants/{name}/plan", given))) {
      onDone();
    }
  }

  return (
    <form className="flex flex-col gap-10" onSubmit={submit}>
      <TermsFields plans={plans} terms={terms} onChange={change} withEnd />
      <div className="flex flex-col gap-4">
        <Problem error={problemOf("plan")} />
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-4">
          <p className="text-soft">{summary}</p>
          <div className="flex flex-wrap gap-3">
            <Button onClick={onDone} disabled={running === "plan"}>
              Abbrechen
            </Button>
            <Button type="submit" look="dark" busy={running === "plan"}>
              Speichern
            </Button>
          </div>
        </div>
      </div>
    </form>
  );
}
