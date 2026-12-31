import { type SubmitEvent, useState } from "react";
import { createPortal } from "react-dom";
import { Outlet, useOutletContext, useParams } from "react-router";
import { call } from "../../api/client";
import { useActions, useRemote } from "../../api/hooks";
import type { Plan, TenantView } from "../../api/schema";
import { Button } from "../../ui/button";
import { Dialog } from "../../ui/dialog";
import { Field } from "../../ui/field";
import { Loading, PageTitle, Problem } from "../../ui/layout";
import { STATES } from "../../ui/status";
import { SubItem, SubMenu } from "../sidebar";

const PAGES = [
  { path: "setup", title: "Technik" },
  { path: "team", title: "Team" },
  { path: "plan", title: "Plan" },
  { path: "billing", title: "Rechnungsadresse" },
  { path: "templates", title: "Templates" },
  { path: "help", title: "Hilfe" },
];

/** What every page works with. Only one change runs at a time, whichever page it comes from. */
export interface CustomerContext {
  tenant: TenantView;
  plans: Plan[];
  /** What the catalog says about the plan of the customer. */
  plan: Plan | undefined;
  /** The change under way. */
  running: string | undefined;
  /** Carries out a change and shows the tenant that comes back. False if it has failed. */
  make: (change: string, send: () => Promise<TenantView>) => Promise<boolean>;
  problemOf: (change: string) => unknown;
  /** Before a form opens that must not show why it has failed the last time. */
  forget: () => void;
}

export const useCustomer = () => useOutletContext<CustomerContext>();

export function Customer() {
  const { name = "" } = useParams();
  return <CustomerPage key={name} name={name} />;
}

function CustomerPage({ name }: { name: string }) {
  const { data, error, reload } = useRemote(() =>
    Promise.all([call("GET /api/tenants/{name}", { path: { name } }), call("GET /api/plans")]),
  );
  if (!data) {
    return error ? <Problem error={error} onRetry={reload} /> : <Loading />;
  }
  return <Loaded tenant={data[0]} plans={data[1]} />;
}

function Loaded({ tenant: first, plans }: { tenant: TenantView; plans: Plan[] }) {
  const [tenant, setTenant] = useState(first);
  const place = useOutletContext<HTMLElement | null>();
  const { running, run, problemOf, forget } = useActions();
  const [renaming, setRenaming] = useState(false);
  const { name, company, status, subscription } = tenant;
  const plan = plans.find((entry) => entry.name === subscription?.plan);
  const context: CustomerContext = {
    tenant,
    plans,
    plan,
    running,
    make: (change, send) => run(change, async () => setTenant(await send())),
    problemOf,
    forget,
  };
  const state = status === "no bundle" ? STATES[status] : STATES[status].toLowerCase();
  return (
    <>
      {place &&
        createPortal(
          <SubMenu label={company || name} labelled="inside">
            {PAGES.map(({ path, title }) => (
              <SubItem key={path} to={`/customers/${name}/${path}`}>
                {title}
              </SubItem>
            ))}
          </SubMenu>,
          place,
        )}
      <header className="flex flex-col gap-1">
        <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1.5">
          <PageTitle>{company || name}</PageTitle>
          <p className="text-soft">
            {plan?.title ?? "Kein Plan"}, {state}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-x-5 text-soft">
          {company && <span>Kürzel {name}</span>}
          <Button
            look="text"
            onClick={() => {
              forget();
              setRenaming(true);
            }}
          >
            {company ? "Firma ändern" : "Firma eintragen"}
          </Button>
        </div>
      </header>
      {renaming && <CompanyDialog {...context} onClose={() => setRenaming(false)} />}
      <Outlet context={context} />
    </>
  );
}

function CompanyDialog(props: CustomerContext & { onClose: () => void }) {
  const { tenant, running, make, problemOf, onClose } = props;

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const company = String(new FormData(event.currentTarget).get("company"));
    const given = { path: { name: tenant.name }, body: { company } };
    if (await make("company", () => call("PUT /api/tenants/{name}/company", given))) {
      onClose();
    }
  }

  return (
    <Dialog
      title={tenant.company ? "Firma ändern" : "Firma eintragen"}
      busy={running === "company"}
      onClose={onClose}
    >
      <form className="flex flex-col gap-5" onSubmit={submit}>
        <Field
          label="Name"
          name="company"
          required
          maxLength={200}
          defaultValue={tenant.company}
          hint={`Das Kürzel ${tenant.name} bleibt, wie es ist.`}
        />
        <Problem error={problemOf("company")} />
        <div className="flex flex-wrap justify-end gap-3">
          <Button onClick={onClose} disabled={running === "company"}>
            Abbrechen
          </Button>
          <Button type="submit" look="dark" busy={running === "company"}>
            Speichern
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
