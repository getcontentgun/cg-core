import { type SubmitEvent, useState } from "react";
import { ApiError, call } from "../api/client";
import { explain, fieldOf } from "../api/explain";
import { useActions } from "../api/hooks";
import type { StartedLogin } from "../api/schema";
import logo from "../logo.svg";
import { Button } from "../ui/button";
import { Field } from "../ui/field";
import { PageTitle, Problem } from "../ui/layout";

interface Started extends StartedLogin {
  email: string;
}

/** Where a sign-in that has begun outlives a reload, for whoever reads the mail on the same phone. */
const KEPT = "login";

/** Codes after which only a new sign-in helps. */
const OVER = ["login_expired", "login_locked"];

export function Login({ onSignedIn }: { onSignedIn: (email: string) => void }) {
  const [started, setStarted] = useState<Started | null>(() =>
    JSON.parse(sessionStorage.getItem(KEPT) ?? "null"),
  );
  const { running, run, problemOf, forget } = useActions();
  const problem = problemOf("login");
  const wrong = fieldOf(problem) && explain(problem).text;

  function keep(next: Started | null) {
    if (next) {
      sessionStorage.setItem(KEPT, JSON.stringify(next));
    } else {
      sessionStorage.removeItem(KEPT);
    }
    setStarted(next);
  }

  function start(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const email = String(new FormData(event.currentTarget).get("email")).trim();
    run("login", async () => {
      keep({ ...(await call("POST /api/login", { body: { email } })), email });
    });
  }

  function finish(event: SubmitEvent<HTMLFormElement>, { id }: Started) {
    event.preventDefault();
    const code = String(new FormData(event.currentTarget).get("code"));
    run("login", async () => {
      try {
        const me = await call("POST /api/login/code", { body: { id, code } });
        keep(null);
        onSignedIn(me.email);
      } catch (error) {
        if (error instanceof ApiError && OVER.includes(error.code ?? "")) {
          keep(null);
        }
        throw error;
      }
    });
  }

  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-6 bg-sidebar px-4 py-8">
      <main className="flex w-full max-w-105 flex-col gap-6 rounded-xl border border-line bg-white px-6 py-8 sm:px-9">
        <img src={logo} alt="ContentGun" width="164" height="19" />
        {started ? (
          <form
            key="code"
            className="flex flex-col gap-5"
            onSubmit={(event) => finish(event, started)}
          >
            <PageTitle leaveFocus>Code eingeben</PageTitle>
            <div className="flex flex-col gap-2 text-soft">
              <p className="wrap-anywhere">
                Ist {started.email} bei ContentGun hinterlegt, kommt gleich eine Mail mit einem
                Code.
              </p>
              <p>
                Kennung dieser Anmeldung: {started.reference}. Dieselbe Kennung steht in der Mail.
              </p>
            </div>
            <Field
              key={started.id}
              label="Code aus der Mail"
              name="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={12}
              required
              autoFocus
              error={wrong}
            />
            {!wrong && <Problem error={problem} />}
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
              <Button type="submit" look="dark" busy={running !== undefined}>
                Anmelden
              </Button>
              <Button
                look="text"
                onClick={() => {
                  forget();
                  keep(null);
                }}
              >
                Andere Adresse verwenden
              </Button>
            </div>
          </form>
        ) : (
          <form key="address" className="flex flex-col gap-5" onSubmit={start}>
            <PageTitle leaveFocus>Anmelden</PageTitle>
            <Field
              label="E-Mail-Adresse"
              name="email"
              type="email"
              autoComplete="email"
              maxLength={254}
              required
              autoFocus
              hint="Du bekommst einen Code per Mail."
              error={wrong}
            />
            {!wrong && <Problem error={problem} />}
            <Button type="submit" look="dark" busy={running !== undefined} className="self-start">
              Code anfordern
            </Button>
          </form>
        )}
      </main>
      <footer className="flex gap-6 text-xs">
        <a href="https://contentgun.de/impressum/" className="text-muted">
          Impressum
        </a>
        <a href="https://contentgun.de/datenschutz/" className="text-muted">
          Datenschutz
        </a>
      </footer>
    </div>
  );
}
