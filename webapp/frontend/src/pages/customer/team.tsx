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
import { DomainNote, UserTable, usersOf } from "../users";
import { useCustomer } from "./customer";

export function Team() {
  const { tenant, plan, running, make, problemOf, forget } = useCustomer();
  /** Whom the form is about. With null it is about somebody new. */
  const [edited, setEdited] = useState<User | null>();
  const [leaving, setLeaving] = useState<User>();
  const { users, domains } = tenant;
  const limit = plan?.users;
  const busy = running !== undefined;

  const edit = (user: User | null) => {
    forget();
    setEdited(user);
  };
  const remove = ({ email }: User) => {
    const given = { path: { name: tenant.name }, body: { email } };
    make("remove-user", () => call("POST /api/tenants/{name}/users/remove", given));
  };

  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Team</h2>
          <p className="mt-1 text-soft">{usersOf(users.length, limit)}</p>
        </div>
        <Button disabled={busy} onClick={() => edit(null)}>
          <AddIcon />
          User eintragen
        </Button>
      </div>
      <Problem error={problemOf("remove-user")} />
      {users.length > 0 && (
        <UserTable
          users={users}
          actions={(user) => (
            <span className="-my-3 inline-flex flex-col items-end gap-x-6 sm:flex-row">
              <Button
                look="text"
                aria-label={`${user.email} bearbeiten`}
                disabled={busy}
                onClick={() => edit(user)}
              >
                Bearbeiten
              </Button>
              <Button
                look="text"
                aria-label={`${user.email} entfernen`}
                disabled={busy}
                onClick={() => setLeaving(user)}
              >
                Entfernen
              </Button>
            </span>
          )}
        />
      )}
      <div className="flex flex-col gap-2.5 text-soft">
        <p>
          Weitere User trägst du hier ein.
          {limit === 1 && " Im Plan ist einer enthalten."}
          {limit && limit > 1 ? ` Im Plan sind ${numberWord(limit)} enthalten.` : ""}
        </p>
        <DomainNote domains={domains} />
      </div>
      {edited !== undefined && <UserDialog user={edited} onClose={() => setEdited(undefined)} />}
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

function UserDialog({ user, onClose }: { user: User | null; onClose: () => void }) {
  const { tenant, running, make, problemOf } = useCustomer();
  const problem = problemOf("user");
  const wrong = fieldOf(problem) && explain(problem).text;
  const busy = running === "user";
  const path = { name: tenant.name };

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget);
    const [name, email] = [String(typed.get("name")), String(typed.get("email"))];
    const send = () =>
      user
        ? call("POST /api/tenants/{name}/users/change", {
            path,
            body: { email: user.email, new_email: email, name },
          })
        : call("POST /api/tenants/{name}/users", { path, body: { name, email } });
    if (await make("user", send)) {
      onClose();
    }
  }

  return (
    <Dialog title={user ? "User bearbeiten" : "User eintragen"} busy={busy} onClose={onClose}>
      <form className="flex flex-col gap-5" onSubmit={submit}>
        <Field label="Name" name="name" required maxLength={200} defaultValue={user?.name} />
        <Field
          label="E-Mail"
          name="email"
          type="email"
          required
          maxLength={254}
          defaultValue={user?.email}
          hint={
            user
              ? "Mit einer neuen Adresse muss sich der User neu anmelden. Die alte gilt dann nicht mehr."
              : "Steht die Adresse schon im Team, ändert sich nur der Name."
          }
          error={wrong}
        />
        {!wrong && <Problem error={problem} />}
        <div className="flex flex-wrap justify-end gap-3">
          <Button onClick={onClose} disabled={busy}>
            Abbrechen
          </Button>
          <Button type="submit" look="dark" busy={busy}>
            {user ? "Speichern" : "Eintragen"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
