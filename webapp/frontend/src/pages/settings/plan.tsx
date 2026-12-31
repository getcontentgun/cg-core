import { MailLink } from "../mail-link";
import { PlanDetails, PlanHead } from "../plan-details";
import { useAccount } from "./settings";

export function OwnPlan() {
  const { plan, subscription, bundles, users } = useAccount().account;
  return (
    <div className="flex flex-col gap-10">
      <PlanHead
        plan={plan}
        subscription={subscription}
        action={
          plan && (
            <MailLink look="plain" subject="Plan">
              Plan ändern oder kündigen
            </MailLink>
          )
        }
      >
        Dein Plan ist hier noch nicht eingetragen. <MailLink subject="Plan">Schreib uns</MailLink>,
        wenn du etwas dazu wissen willst.
      </PlanHead>
      {plan && subscription && (
        <PlanDetails
          plan={plan}
          subscription={subscription}
          brands={bundles.length}
          users={users.length}
          title="In deinem Plan enthalten"
        />
      )}
    </div>
  );
}
