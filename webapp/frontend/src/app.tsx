import { useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router";
import { call, SIGNED_OUT } from "./api/client";
import { Billing } from "./pages/customer/billing";
import { Customer } from "./pages/customer/customer";
import { PlanTab } from "./pages/customer/plan";
import { Setup } from "./pages/customer/setup";
import { Team } from "./pages/customer/team";
import { Customers } from "./pages/customers";
import { Frame } from "./pages/frame";
import { Login } from "./pages/login";
import { NewCustomer } from "./pages/new-customer";
import { NotFound } from "./pages/not-found";
import { Problem } from "./ui/layout";

/** Whoever has not signed in sees the sign-in, at any address, and then the page that belongs to
 * the address. */
export function App() {
  const [email, setEmail] = useState<string | null>();
  const [problem, setProblem] = useState<unknown>();

  const start = useCallback(() => {
    setProblem(undefined);
    call("GET /api/me").then((me) => setEmail(me.email), setProblem);
  }, []);
  useEffect(() => {
    const signedOut = () => setEmail(null);
    window.addEventListener(SIGNED_OUT, signedOut);
    start();
    return () => window.removeEventListener(SIGNED_OUT, signedOut);
  }, [start]);

  if (email === null) {
    return <Login onSignedIn={setEmail} />;
  }
  if (email === undefined) {
    return (
      <main className="p-8">
        <Problem error={problem} onRetry={start} />
      </main>
    );
  }
  return (
    <Routes>
      <Route element={<Frame email={email} onSignedOut={() => setEmail(null)} />}>
        <Route index element={<Navigate to="/customers" replace />} />
        <Route path="customers" element={<Customers />} />
        <Route path="new-customer" element={<NewCustomer />} />
        <Route path="customers/:name" element={<Customer />}>
          <Route index element={<Navigate to="setup" replace />} />
          <Route path="setup" element={<Setup />} />
          <Route path="team" element={<Team />} />
          <Route path="plan" element={<PlanTab />} />
          <Route path="billing" element={<Billing />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
