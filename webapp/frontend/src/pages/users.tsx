import type { ReactNode } from "react";
import type { User } from "../api/schema";
import { listed } from "../lib/format";
import { Cell, Head, RowHead, Table } from "../ui/table";

const ROLES: Record<string, string> = { owner: "Owner" };

interface UserTableProps {
  users: User[];
  /** What can be done with a user. */
  actions?: (user: User) => ReactNode;
}

export function UserTable({ users, actions }: UserTableProps) {
  // A phone has no room for both, and the role is the same for everybody so far.
  const role = actions ? "hidden sm:table-cell" : "";
  return (
    <Table>
      <thead>
        <tr>
          <Head className="sm:w-[32%]">Name</Head>
          <Head className="hidden sm:table-cell sm:w-[38%]">E-Mail</Head>
          <Head className={role}>Rolle</Head>
          {actions && (
            <Head>
              <span className="sr-only">Ändern</span>
            </Head>
          )}
        </tr>
      </thead>
      <tbody>
        {users.map((user) => (
          <tr key={user.email}>
            <RowHead>
              <span className={user.name ? "font-medium" : "hidden text-muted sm:inline"}>
                {user.name || "Kein Name"}
              </span>
              <span className="block wrap-anywhere sm:hidden">{user.email}</span>
            </RowHead>
            <Cell className="hidden wrap-anywhere sm:table-cell">{user.email}</Cell>
            <Cell className={role}>{ROLES[user.role] ?? user.role}</Cell>
            {actions && <Cell className="text-right">{actions(user)}</Cell>}
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

export const usersOf = (used: number, limit: number | null | undefined) =>
  limit ? `${used} von ${limit} Usern` : `${used} User`;

/** Who may use the connector besides the users. */
export function DomainNote({ domains }: { domains: string[] }) {
  return domains.length ? (
    <p>Am Connector im Chat kann sich außerdem jede Adresse von {listed(domains)} anmelden.</p>
  ) : null;
}
