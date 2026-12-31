import { Link } from "react-router";
import { buttonClass } from "../ui/button";
import { PageTitle } from "../ui/layout";

export function NotFound() {
  return (
    <>
      <PageTitle>Diese Seite gibt es nicht</PageTitle>
      <Link to="/customers" className={`${buttonClass("plain")} self-start`}>
        Zu den Kunden
      </Link>
    </>
  );
}
