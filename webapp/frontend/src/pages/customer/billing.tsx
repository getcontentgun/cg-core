import { call } from "../../api/client";
import { BillingForm } from "../billing-form";
import { useCustomer } from "./customer";

export function Billing() {
  const { tenant, running, make, problemOf } = useCustomer();
  const { name, company, billing } = tenant;
  return (
    <BillingForm
      billing={billing}
      company={company}
      busy={running === "billing"}
      problem={problemOf("billing")}
      onSave={(body) =>
        make("billing", () => call("PUT /api/tenants/{name}/billing", { path: { name }, body }))
      }
    />
  );
}
