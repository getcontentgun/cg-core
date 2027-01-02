import { type ReactNode, useState } from "react";
import { Link } from "react-router";
import { call } from "../../api/client";
import type { Payment as PaymentView } from "../../api/schema";
import { longDay, timeOf } from "../../lib/format";
import { Button, buttonClass } from "../../ui/button";
import { Copyable } from "../../ui/copy";
import { Problem, Section } from "../../ui/layout";
import { useCustomer } from "./customer";

type State = PaymentView["state"];

const day = ({ day }: PaymentView) => (day ? longDay(day) : "");

const STATES: Record<State, (payment: PaymentView) => string> = {
  none: () => "Noch keine Zahlungsart",
  trial: (payment) => `Erste Abbuchung am ${day(payment)}`,
  charging: () => "Abbuchung läuft",
  paid: (payment) => `Bezahlt bis ${day(payment)}`,
  failed: () => "Zahlung gescheitert",
  invoice_problem: () => "Problem mit der Rechnung",
  ended: () => "Beendet",
};

const NOTES: Partial<Record<State, ReactNode>> = {
  none: "Über den Link gibt der Kunde Lastschrift oder Karte an. Danach bucht Stripe von selbst ab und schickt ihm die Rechnungen.",
  charging: "Eine Lastschrift ist einige Werktage unterwegs.",
  failed: "Stripe versucht es meistens von selbst noch einmal. Gesperrt ist nichts.",
  invoice_problem: (
    <>
      Meistens liegt es an der <Link to="../billing">Rechnungsadresse</Link>. Speichere sie noch
      einmal, dann prüft Stripe sie neu.
    </>
  ),
  ended: "Stripe bucht nichts mehr ab. Mit einem neuen Link geht es weiter.",
};

const isOpen = ({ state }: PaymentView) => state === "none" || state === "ended";

/** How the customer pays, and the link on which it enters that. */
export function Payment({ payment }: { payment: PaymentView }) {
  const { tenant, running, make, problemOf } = useCustomer();
  const [link, setLink] = useState<{ url: string; expires_at: number }>();
  const { state, problem } = payment;
  const create = () =>
    make("checkout", async () => {
      const given = { path: { name: tenant.name } };
      const made = await call("POST /api/tenants/{name}/checkout", given);
      setLink(made);
      return made.tenant;
    });
  return (
    <Section title="Zahlung">
      <div className="-mt-1 flex flex-col gap-1">
        <p className={state === "failed" || problem ? "text-danger" : undefined}>
          {STATES[state](payment)}
        </p>
        {problem && (
          <p lang="en" className="text-sm text-soft">
            {problem}
          </p>
        )}
        {NOTES[state] && <p className="max-w-180 text-soft">{NOTES[state]}</p>}
      </div>
      {isOpen(payment) && link && (
        <div className="flex max-w-180 flex-col gap-2">
          <p className="text-soft">
            Schick dem Kunden diesen Link. Er gilt bis zum {timeOf(link.expires_at)} Uhr. Du siehst
            ihn nur jetzt, und ein neuer ersetzt ihn.
          </p>
          <Copyable>{link.url}</Copyable>
        </div>
      )}
      <Problem error={problemOf("checkout")} />
      {isOpen(payment) && (
        <div className="flex flex-wrap gap-3">
          {link && (
            <a href={link.url} target="_blank" rel="noopener" className={buttonClass("dark")}>
              Link öffnen
            </a>
          )}
          <Button busy={running === "checkout"} disabled={running !== undefined} onClick={create}>
            {link ? "Neuen Zahlungslink erzeugen" : "Zahlungslink erzeugen"}
          </Button>
        </div>
      )}
    </Section>
  );
}

/** What a change of the plan means for the money. */
export function PaymentEffect({ payment }: { payment: PaymentView }) {
  if (isOpen(payment)) {
    return (
      <p className="text-soft">
        Hast du schon einen Zahlungslink verschickt, gilt er danach nicht mehr.
      </p>
    );
  }
  return (
    <p className="text-soft">
      {payment.state === "trial"
        ? "Der Kunde hat seine Zahlungsart schon angegeben. Bis zur ersten Abbuchung kostet eine Änderung nichts."
        : "Der Kunde zahlt schon. Einen neuen Preis verrechnet Stripe anteilig mit der nächsten Rechnung, einen Wechsel zwischen monatlich und jährlich bucht es sofort ab. Beginn und Gratismonate ändern nichts mehr."}
    </p>
  );
}
