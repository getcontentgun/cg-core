import { useCallback, useEffect, useMemo, useState } from "react";
import { Navigate, Route, Routes } from "react-router";
import { call, SIGNED_OUT } from "./api/client";
import type { Me } from "./api/schema";
import { OwnBrands } from "./pages/brands";
import { Billing } from "./pages/customer/billing";
import { CustomerBrands } from "./pages/customer/brands";
import { Customer } from "./pages/customer/customer";
import { PlanTab } from "./pages/customer/plan";
import { Setup } from "./pages/customer/setup";
import { Team } from "./pages/customer/team";
import { Customers } from "./pages/customers";
import { Frame } from "./pages/frame";
import { Help } from "./pages/help";
import { Login } from "./pages/login";
import { NewCustomer } from "./pages/new-customer";
import { NotFound } from "./pages/not-found";
import { isOwner, SessionContext, startOf } from "./pages/session";
import { OwnBilling } from "./pages/settings/billing";
import { OwnPlan } from "./pages/settings/plan";
import { Profile } from "./pages/settings/profile";
import { OwnAccount, Settings } from "./pages/settings/settings";
import { OwnTeam } from "./pages/settings/team";
import { TemplatePage } from "./pages/template";
import { Templates } from "./pages/templates";
import { Thanks } from "./pages/thanks";
import { Problem } from "./ui/layout";

/** Stripe sends people here who never sign in, so that page comes before the question who it is. */
export function App() {
  return (
    <Routes>
      <Route path="danke" element={<Thanks />} />
      <Route path="*" element={<SignedIn />} />
    </Routes>
  );
}

/** Whoever has not signed in sees the sign-in, at any address, and then the page that belongs to
 * the address. */
function SignedIn() {
  const [me, setMe] = useState<Me | null>();
  const [problem, setProblem] = useState<unknown>();
  const session = useMemo(() => me && { me, setMe }, [me]);

  const start = useCallback(() => {
    setProblem(undefined);
    call("GET /api/me").then(setMe, setProblem);
  }, []);
  useEffect(() => {
    const signedOut = () => setMe(null);
    window.addEventListener(SIGNED_OUT, signedOut);
    start();
    return () => window.removeEventListener(SIGNED_OUT, signedOut);
  }, [start]);

  if (me === null) {
    return <Login onSignedIn={setMe} />;
  }
  if (!session) {
    return (
      <main className="p-8">
        <Problem error={problem} onRetry={start} />
      </main>
    );
  }
  return (
    <SessionContext value={session}>
      <OwnBrands>
        <Pages me={session.me} />
      </OwnBrands>
    </SessionContext>
  );
}

/** The same for the users of a tenant and for the admin who has opened it. */
const WITH_BRANDS = (
  <>
    <Route path="templates" element={<Templates />} />
    <Route path="templates/:bundle" element={<Templates />} />
    <Route path="templates/:bundle/:template" element={<TemplatePage />} />
    <Route path="help" element={<Help />} />
  </>
);

/** What somebody may not see is not there for them, as in the service. */
function Pages({ me }: { me: Me }) {
  return (
    <Routes>
      <Route element={<Frame />}>
        <Route index element={<Navigate to={startOf(me)} replace />} />
        {me.is_admin && (
          <>
            <Route path="customers" element={<Customers />} />
            <Route path="new-customer" element={<NewCustomer />} />
            <Route path="customers/:name" element={<Customer />}>
              <Route index element={<Navigate to="setup" replace />} />
              <Route path="setup" element={<Setup />} />
              <Route path="team" element={<Team />} />
              <Route path="plan" element={<PlanTab />} />
              <Route path="billing" element={<Billing />} />
              <Route element={<CustomerBrands />}>{WITH_BRANDS}</Route>
            </Route>
          </>
        )}
        {me.tenant && (
          <>
            {WITH_BRANDS}
            <Route path="settings" element={<Settings />}>
              <Route index element={<Navigate to="profile" replace />} />
              <Route path="profile" element={<Profile />} />
              {isOwner(me) && (
                <Route element={<OwnAccount />}>
                  <Route path="team" element={<OwnTeam />} />
                  <Route path="plan" element={<OwnPlan />} />
                  <Route path="billing" element={<OwnBilling />} />
                </Route>
              )}
            </Route>
          </>
        )}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
