import type { SubmitEvent } from "react";
import { call } from "../../api/client";
import { useActions } from "../../api/hooks";
import { Button } from "../../ui/button";
import { Field } from "../../ui/field";
import { Problem, Saved } from "../../ui/layout";
import { useSaved } from "../../ui/moment";
import { useSession } from "../session";

export function Profile() {
  const { me, setMe } = useSession();
  const { running, run, problemOf } = useActions();
  const [saved, setSaved] = useSaved();

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = String(new FormData(event.currentTarget).get("name"));
    setSaved(false);
    setSaved(await run("name", async () => setMe(await call("PUT /api/me", { body: { name } }))));
  }

  return (
    <form
      className="flex max-w-180 flex-col gap-8"
      onSubmit={submit}
      onChange={() => setSaved(false)}
    >
      <h2 className="text-lg font-semibold">Profil</h2>
      <div className="flex flex-col gap-5">
        <Field
          label="Name"
          name="name"
          autoComplete="name"
          required
          maxLength={200}
          pattern=".*\S.*"
          defaultValue={me.name}
        />
        <Field
          label="E-Mail"
          type="email"
          readOnly
          value={me.email}
          hint="Mit dieser Adresse meldest du dich an, hier und am Connector im Chat. Ändern können wir sie für dich."
        />
      </div>
      <Problem error={problemOf("name")} />
      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" look="dark" busy={running !== undefined}>
          Speichern
        </Button>
        <Saved shown={saved} />
      </div>
    </form>
  );
}
