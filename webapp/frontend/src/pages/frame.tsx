import { useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigationType } from "react-router";
import logo from "../logo.svg";
import { startOf, useSession } from "./session";
import { Sidebar } from "./sidebar";
import { UserMenu } from "./user-menu";

/** The browser begins at the top only with a page that it loads itself. */
function useTopOfPage() {
  const location = useLocation();
  const goesBack = useNavigationType() === "POP";
  useEffect(() => {
    if (!location.hash && !goesBack) {
      window.scrollTo(0, 0);
    }
  }, [location, goesBack]);
}

export function Frame() {
  const { me } = useSession();
  const [customerPlace, setCustomerPlace] = useState<HTMLElement | null>(null);
  useTopOfPage();
  return (
    <div className="flex min-h-dvh flex-col wide:flex-row">
      <aside className="bg-sidebar wide:w-71 wide:shrink-0">
        <div className="flex flex-wrap items-center justify-between gap-y-2 px-3.5 pt-3 pb-2 wide:sticky wide:top-0 wide:h-dvh wide:flex-col wide:flex-nowrap wide:items-stretch wide:justify-start wide:gap-7 wide:pt-6.5 wide:pb-3.5">
          <Link to={startOf(me)} className="ml-2.5 self-center wide:self-start">
            <img src={logo} alt="ContentGun" width="164" height="19" />
          </Link>
          <Sidebar onCustomerPlace={setCustomerPlace} />
          <UserMenu />
        </div>
      </aside>
      <main className="min-w-0 grow px-[clamp(20px,4vw,56px)] pt-8 pb-16 wide:pt-11">
        <div className="mx-auto flex max-w-280 flex-col gap-8 wide:gap-10">
          <Outlet context={customerPlace} />
        </div>
      </main>
    </div>
  );
}
