import type { ReactNode } from "react";
import type { Plan, Subscription } from "../api/schema";
import { count, longDay, number, price, today } from "../lib/format";
import { includedIn, ON_REQUEST, TEMPLATES } from "../lib/plans";
import { IncludedIcon } from "../ui/icons";
import { Row } from "../ui/layout";

interface PlanHeadProps {
  plan: Plan | null | undefined;
  subscription: Subscription | null;
  /** What stands in place of the price as long as there is no plan. */
  children: ReactNode;
  action: ReactNode;
}

/** The name of a plan with its price, and what can be done about it. */
export function PlanHead({ plan, subscription, children, action }: PlanHeadProps) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
      <div>
        <h2 className="text-lg font-semibold">Plan</h2>
        <p className="mt-3.5 font-display text-3xl font-medium">{plan?.title ?? "Kein Plan"}</p>
        <p className="mt-1.5 text-soft">
          {subscription
            ? `${price(subscription.price_cents, subscription.period)}, zzgl. MwSt.`
            : children}
        </p>
      </div>
      {action}
    </div>
  );
}

const usedOf = (used: number, limit: number | null) =>
  limit === null
    ? `${number(used)}, unbegrenzt (Fair Use)`
    : `${number(used)} von ${number(limit)}`;

interface PlanDetailsProps {
  plan: Plan;
  subscription: Subscription;
  brands: number;
  users: number;
  /** The heading above what the plan includes. */
  title: string;
  /** Below all of it. */
  children?: ReactNode;
}

export function PlanDetails(props: PlanDetailsProps) {
  const { plan, subscription, brands, users, title, children } = props;
  const { period, starts_on, free_months, ends_on } = subscription;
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
        <Row title="Marken">{usedOf(brands, plan.brands)}</Row>
        <Row title="User">{usedOf(users, plan.users)}</Row>
        {TEMPLATES[plan.name] && <Row title="Templates">{TEMPLATES[plan.name]}</Row>}
        <Row title="Renderings">
          {plan.renderings === null ? "Unbegrenzt" : `${number(plan.renderings)} im Monat`} (Fair
          Use)
        </Row>
      </dl>
      <section className="flex flex-col gap-4.5">
        <h3 className="text-[1rem] font-semibold">{title}</h3>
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
        {children}
      </section>
    </>
  );
}
