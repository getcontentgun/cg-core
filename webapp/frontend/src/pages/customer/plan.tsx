import { type SubmitEvent, useState } from "react";
import { Link } from "react-router";
import { call } from "../../api/client";
import { differs, MODULES } from "../../lib/plans";
import { Button } from "../../ui/button";
import { Problem } from "../../ui/layout";
import { PlanDetails, PlanHead } from "../plan-details";
import { TermsFields, useTerms } from "../terms";
import { useCustomer } from "./customer";
import { Payment, PaymentEffect } from "./payment";

export function PlanTab() {
  const { tenant, plan, forget } = useCustomer();
  const [editing, setEditing] = useState(false);
  const { subscription, bundles, users, modules, payment } = tenant;
  if (editing) {
    return <PlanForm onDone={() => setEditing(false)} />;
  }
  const edit = () => {
    forget();
    setEditing(true);
  };
  return (
    <div className="flex flex-col gap-10">
      <PlanHead
        plan={plan}
        subscription={subscription}
        action={<Button onClick={edit}>{plan ? "Plan ändern" : "Plan eintragen"}</Button>}
      >
        Was vereinbart ist, trägst du hier ein.
      </PlanHead>
      {plan && subscription && (
        <PlanDetails
          plan={plan}
          subscription={subscription}
          brands={bundles.length}
          users={users.length}
          title="Im Plan enthalten"
        >
          {MODULES.some(({ name }) => differs(plan, name, modules.includes(name))) && (
            <p className="text-warning">
              Die Module weichen vom Plan ab. Umschalten kannst du sie unter{" "}
              <Link to="../setup">Technik</Link>.
            </p>
          )}
        </PlanDetails>
      )}
      {subscription && payment && <Payment payment={payment} />}
    </div>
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
    <form className="flex max-w-180 flex-col gap-10" onSubmit={submit}>
      <TermsFields plans={plans} terms={terms} onChange={change} withEnd />
      <div className="flex flex-col gap-4">
        {tenant.subscription && tenant.payment && <PaymentEffect payment={tenant.payment} />}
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
