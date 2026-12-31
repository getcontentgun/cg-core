import { useState } from "react";
import { Outlet, useOutletContext } from "react-router";
import { call } from "../../api/client";
import { useRemote } from "../../api/hooks";
import type { Account } from "../../api/schema";
import { Loading, PageTitle, Problem } from "../../ui/layout";

export function Settings() {
  return (
    <>
      <PageTitle>Einstellungen</PageTitle>
      <Outlet />
    </>
  );
}

interface AccountContext {
  account: Account;
  setAccount: (account: Account) => void;
}

export const useAccount = () => useOutletContext<AccountContext>();

/** Loads what the owner sees of the own tenant, for all pages that show some of it. */
export function OwnAccount() {
  const { data, error, reload } = useRemote(() => call("GET /api/account"));
  if (!data) {
    return error ? <Problem error={error} onRetry={reload} /> : <Loading />;
  }
  return <Loaded account={data} />;
}

function Loaded({ account: first }: { account: Account }) {
  const [account, setAccount] = useState(first);
  return <Outlet context={{ account, setAccount } satisfies AccountContext} />;
}
