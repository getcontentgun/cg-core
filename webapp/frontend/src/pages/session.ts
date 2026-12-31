import { createContext, useContext } from "react";
import type { Me } from "../api/schema";

interface Session {
  me: Me;
  /** Without anybody the sign-in comes back. */
  setMe: (me: Me | null) => void;
}

export const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) {
    throw new Error("Nobody has signed in.");
  }
  return session;
}

/** The page to begin with. */
export const startOf = ({ is_admin }: Me) => (is_admin ? "/customers" : "/templates");

/** Whether somebody sees the team, the plan and the billing address of their own tenant. */
export const isOwner = ({ tenant }: Me) => tenant?.role === "owner";
