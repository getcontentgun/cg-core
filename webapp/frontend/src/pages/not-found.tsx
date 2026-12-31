import { Link } from "react-router";
import { buttonClass } from "../ui/button";
import { PageTitle } from "../ui/layout";
import { startOf, useSession } from "./session";

export function NotFound() {
  const { me } = useSession();
  return (
    <>
      <PageTitle>Diese Seite gibt es nicht</PageTitle>
      <Link to={startOf(me)} className={`${buttonClass("plain")} self-start`}>
        {me.is_admin ? "Zu den Kunden" : "Zu den Templates"}
      </Link>
    </>
  );
}
