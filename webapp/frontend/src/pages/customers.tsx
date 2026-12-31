import { useId, useState } from "react";
import { Link } from "react-router";
import { call } from "../api/client";
import { useRemote } from "../api/hooks";
import type { Plan, TenantView } from "../api/schema";
import { price, termsOf } from "../lib/format";
import { buttonClass } from "../ui/button";
import { AddIcon, SearchIcon } from "../ui/icons";
import { Loading, PageTitle, Problem } from "../ui/layout";
import { Status } from "../ui/status";
import { Cell, Head, RowHead, Table } from "../ui/table";

const load = () => Promise.all([call("GET /api/tenants"), call("GET /api/plans")]);

export function Customers() {
  const { data, error, reload } = useRemote(load);
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <PageTitle>Kunden</PageTitle>
        <Link to="/new-customer" className={buttonClass("dark")}>
          <AddIcon />
          Kunde anlegen
        </Link>
      </div>
      {data ? (
        <CustomerList tenants={data[0]} plans={data[1]} />
      ) : error ? (
        <Problem error={error} onRetry={reload} />
      ) : (
        <Loading />
      )}
    </>
  );
}

const nameOf = (tenant: TenantView) => tenant.company || tenant.name;

function matches(tenant: TenantView, wanted: string): boolean {
  const { name, company, users } = tenant;
  return [name, company, ...users.map((user) => user.email)].some((text) =>
    text.toLowerCase().includes(wanted),
  );
}

function CustomerList({ tenants, plans }: { tenants: TenantView[]; plans: Plan[] }) {
  const id = useId();
  const [typed, setTyped] = useState("");
  const wanted = typed.trim().toLowerCase();
  const shown = tenants
    .filter((tenant) => matches(tenant, wanted))
    .sort((one, other) => nameOf(one).localeCompare(nameOf(other), "de"));

  if (tenants.length === 0) {
    return <p className="text-soft">Es gibt noch keinen Kunden.</p>;
  }
  return (
    <div className="flex flex-col gap-7">
      <div className="relative max-w-90 wide:-mt-2">
        <label htmlFor={id} className="absolute top-3 left-3.5 text-muted">
          <span className="sr-only">Kunden suchen</span>
          <SearchIcon />
        </label>
        <input
          id={id}
          type="search"
          placeholder="Firma, Kürzel oder E-Mail"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          className="min-h-11 w-full rounded-lg border border-control bg-white pr-3 pl-11 placeholder:text-muted"
        />
      </div>
      <p role="status" className={shown.length ? "sr-only" : "text-soft"}>
        {shown.length ? `${shown.length} von ${tenants.length} Kunden` : "Kein Kunde passt dazu."}
      </p>
      {shown.length > 0 && (
        <Table>
          <thead>
            <tr>
              <Head className="lg:w-[26%]">Kunde</Head>
              <Head className="lg:w-[14%]">Plan</Head>
              <Head className="hidden sm:table-cell lg:w-[20%]">Preis</Head>
              <Head className="hidden lg:table-cell lg:w-[24%]">Owner</Head>
              <Head className="lg:w-[16%]">Status</Head>
            </tr>
          </thead>
          <tbody>
            {shown.map((tenant) => (
              <CustomerRow key={tenant.name} tenant={tenant} plans={plans} />
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}

function CustomerRow({ tenant, plans }: { tenant: TenantView; plans: Plan[] }) {
  const { name, company, status, subscription, users } = tenant;
  const plan = plans.find((entry) => entry.name === subscription?.plan);
  return (
    <tr>
      <RowHead>
        <Link to={`/customers/${name}`} className="block font-medium text-ink wrap-anywhere">
          {nameOf(tenant)}
        </Link>
        {company && <span className="text-xs text-muted">{name}</span>}
      </RowHead>
      <Cell>{plan?.title ?? "Kein Plan"}</Cell>
      <Cell className="hidden sm:table-cell">
        {subscription && (
          <>
            <span className="block">{price(subscription.price_cents, subscription.period)}</span>
            <span className="text-xs text-muted">{termsOf(subscription)}</span>
          </>
        )}
      </Cell>
      <Cell className="hidden wrap-anywhere lg:table-cell">{users[0]?.email}</Cell>
      <Cell>
        <Status>{status}</Status>
      </Cell>
    </tr>
  );
}
