import { call } from "../../api/client";
import { useActions } from "../../api/hooks";
import { BillingForm } from "../billing-form";
import { useAccount } from "./settings";

export function OwnBilling() {
  const { account, setAccount } = useAccount();
  const { running, run, problemOf } = useActions();
  return (
    <BillingForm
      billing={account.billing}
      company={account.company}
      busy={running !== undefined}
      problem={problemOf("billing")}
      onSave={(body) =>
        run("billing", async () => setAccount(await call("PUT /api/account/billing", { body })))
      }
    />
  );
}
