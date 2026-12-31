import { type SubmitEvent, useState } from "react";
import { call } from "../../api/client";
import { explain, fieldOf } from "../../api/explain";
import type { User } from "../../api/schema";
import { numberWord } from "../../lib/format";
import { Button } from "../../ui/button";
import { Confirm, Dialog } from "../../ui/dialog";
import { Field } from "../../ui/field";
import { AddIcon } from "../../ui/icons";
import { Problem } from "../../ui/layout";
import { Cell, Head, RowHead, Table } from "../../ui/table";
import { useCustomer } from "./customer";

const ROLES: Record<string, string> = { owner: "Owner" };

export function Team() {
  const { tenant, plan, running, make, problemOf, forget } = useCustomer();
  const [adding, setAdding] = useState(false);
  const [leaving, setLeaving] = useState<User>();
  const { users, domains } = tenant;
  const limit = plan?.users;

  const remove = ({ email }: User) => {
    const given = { path: { name: tenant.name }, body: { email } };
    make("remove-user", () => call("POST /api/tenants/{name}/users/remove", given));
  };

  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Team</h2>
          <p className="mt-1 text-soft">
            {limit ? `${users.length} von ${limit} Usern` : `${users.length} User`}
          </p>
        </div>
        <Button
          disabled={running !== undefined}
          onClick={() => {
            forget();
            setAdding(true);
          }}
        >
          <AddIcon />
          User eintragen
        </Button>
      </div>
      <Problem error={problemOf("remove-user")} />
      {users.length > 0 && (
        <Table>
          <thead>
            <tr>
              <Head className="sm:w-[32%]">Name</Head>
              <Head className="hidden sm:table-cell sm:w-[38%]">E-Mail</Head>
              <Head>Rolle</Head>
              <Head>
                <span className="sr-only">Entfernen</span>
              </Head>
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
                <Cell>{ROLES[user.role] ?? user.role}</Cell>
                <Cell className="text-right">
                  <Button
                    look="text"
                    aria-label={`${user.email} entfernen`}
                    className="-my-3"
                    disabled={running !== undefined}
                    onClick={() => setLeaving(user)}
                  >
                    Entfernen
                  </Button>
                </Cell>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      <div className="flex flex-col gap-2.5 text-soft">
        <p>
          Weitere User trägst du hier ein.
          {limit === 1 && " Im Plan ist einer enthalten."}
          {limit && limit > 1 ? ` Im Plan sind ${numberWord(limit)} enthalten.` : ""}
        </p>
        {domains.length > 0 && (
          <p>
            Am Connector im Chat kann sich außerdem jede Adresse von{" "}
            {new Intl.ListFormat("de", { type: "conjunction" }).format(domains)} anmelden.
          </p>
        )}
      </div>
      {adding && <UserDialog onClose={() => setAdding(false)} />}
      {leaving && (
        <Confirm
          title="User entfernen?"
          yes="Entfernen"
          onYes={() => remove(leaving)}
          onClose={() => setLeaving(undefined)}
        >
          <p className="wrap-anywhere">{leaving.email} kann sich danach nicht mehr anmelden.</p>
          {domains.includes(leaving.email.split("@")[1] ?? "") && (
            <p>
              Nur am Connector geht es weiter, weil sich dort jede Adresse von{" "}
              {leaving.email.split("@")[1]} anmelden kann.
            </p>
          )}
        </Confirm>
      )}
    </div>
  );
}

function UserDialog({ onClose }: { onClose: () => void }) {
  const { tenant, running, make, problemOf } = useCustomer();
  const problem = problemOf("add-user");
  const wrong = fieldOf(problem) && explain(problem).text;

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget);
    const body = { name: String(typed.get("name")), email: String(typed.get("email")) };
    const given = { path: { name: tenant.name }, body };
    if (await make("add-user", () => call("POST /api/tenants/{name}/users", given))) {
      onClose();
    }
  }

  return (
    <Dialog title="User eintragen" busy={running === "add-user"} onClose={onClose}>
      <form className="flex flex-col gap-5" onSubmit={submit}>
        <Field label="Name" name="name" required maxLength={200} />
        <Field
          label="E-Mail"
          name="email"
          type="email"
          required
          maxLength={254}
          hint="Steht die Adresse schon im Team, ändert sich nur der Name."
          error={wrong}
        />
        {!wrong && <Problem error={problem} />}
        <div className="flex flex-wrap justify-end gap-3">
          <Button onClick={onClose} disabled={running === "add-user"}>
            Abbrechen
          </Button>
          <Button type="submit" look="dark" busy={running === "add-user"}>
            {running === "add-user" ? "Wird eingetragen …" : "Eintragen"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
