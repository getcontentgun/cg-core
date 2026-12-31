import { MailLink } from "../mail-link";
import { DomainNote, UserTable, usersOf } from "../users";
import { useAccount } from "./settings";

export function OwnTeam() {
  const { users, plan, domains } = useAccount().account;
  return (
    <div className="flex flex-col gap-8">
      <div>
        <h2 className="text-lg font-semibold">Team</h2>
        <p className="mt-1 text-soft">{usersOf(users.length, plan?.users)}</p>
      </div>
      <UserTable users={users} />
      <div className="flex flex-col gap-2.5 text-soft">
        <p>
          Du willst jemanden dazuholen?{" "}
          <MailLink subject="Neuer User">Schreib uns die Adresse</MailLink>, wir tragen sie ein.
        </p>
        <DomainNote domains={domains} />
      </div>
    </div>
  );
}
