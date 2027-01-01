import { PageTitle } from "../ui/layout";
import { Outside } from "./outside";

/** Where somebody comes back to who has entered at Stripe how to pay. Often that is a colleague who
 * has no access to ContentGun. */
export function Thanks() {
  return (
    <Outside>
      <PageTitle>Danke</PageTitle>
      <div className="flex flex-col gap-2 text-soft">
        <p>Deine Zahlungsart ist hinterlegt. Die Rechnungen kommen per Mail.</p>
        <p>Mehr ist nicht zu tun, du kannst diese Seite schließen.</p>
      </div>
    </Outside>
  );
}
