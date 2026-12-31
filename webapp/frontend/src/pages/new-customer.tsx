import { type SubmitEvent, useState } from "react";
import { Link } from "react-router";
import { call } from "../api/client";
import { explain, fieldOf } from "../api/explain";
import { useActions, useRemote } from "../api/hooks";
import type { NewKey, Plan, TenantView } from "../api/schema";
import { suggestedName } from "../lib/names";
import { differs, MODULES, type Module } from "../lib/plans";
import { Button, buttonClass } from "../ui/button";
import { Copyable } from "../ui/copy";
import { Field, FieldGrid } from "../ui/field";
import { Arrival, BackLink, Loading, NewApiKey, PageTitle, Problem, Section } from "../ui/layout";
import { Switch } from "../ui/switch";
import { TermsFields, useTerms } from "./terms";

export function NewCustomer() {
  const { data: plans, error, reload } = useRemote(() => call("GET /api/plans"));
  const [added, setAdded] = useState<NewKey>();
  return (
    <>
      <BackLink to="/customers">Kunden</BackLink>
      <div className="-mt-4 wide:-mt-6">
        <PageTitle>Kunde anlegen</PageTitle>
      </div>
      {added ? (
        <Added tenant={added.tenant} apiKey={added.key} />
      ) : plans ? (
        <NewCustomerForm plans={plans} onAdded={setAdded} />
      ) : error ? (
        <Problem error={error} onRetry={reload} />
      ) : (
        <Loading />
      )}
    </>
  );
}

interface FormProps {
  plans: Plan[];
  onAdded: (added: NewKey) => void;
}

function NewCustomerForm({ plans, onAdded }: FormProps) {
  const [company, setCompany] = useState("");
  const [name, setName] = useState<string>();
  const { plan, terms, summary, change, agreement } = useTerms(plans);
  const [switched, setSwitched] = useState<Partial<Record<Module, boolean>>>({});
  const { running, run, problemOf } = useActions();

  const problem = problemOf("add");
  const field = fieldOf(problem);
  const errorAt = (wanted: string) => (field === wanted ? explain(problem).text : undefined);
  const isOn = (module: Module) => switched[module] ?? plan[module];

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget);
    const body = {
      name: name ?? suggestedName(company),
      company,
      owner_name: String(typed.get("owner_name")),
      owner_email: String(typed.get("owner_email")),
      agreement: agreement(),
      modules: MODULES.map((module) => module.name).filter(isOn),
    };
    run("add", async () => onAdded(await call("POST /api/tenants", { body })));
  }

  return (
    <form className="flex max-w-190 flex-col gap-12" onSubmit={submit}>
      <Section title="Firma">
        <FieldGrid>
          <Field
            label="Name"
            required
            maxLength={200}
            value={company}
            onChange={(event) => setCompany(event.target.value)}
          />
          <Field
            label="Kürzel"
            required
            maxLength={100}
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            value={name ?? suggestedName(company)}
            onChange={(event) => setName(event.target.value)}
            hint="Steht vor jedem Template und bleibt für immer gleich."
            error={errorAt("name")}
          />
        </FieldGrid>
      </Section>
      <Section title="Erster Owner">
        <FieldGrid>
          <Field label="Name" name="owner_name" required maxLength={200} />
          <Field
            label="E-Mail"
            name="owner_email"
            type="email"
            required
            maxLength={254}
            hint="Für die Anmeldung, hier und am Connector."
            error={errorAt("email")}
          />
        </FieldGrid>
      </Section>
      <TermsFields
        plans={plans}
        terms={terms}
        onChange={(changes) => {
          if (changes.plan) {
            setSwitched({});
          }
          change(changes);
        }}
      />
      <Section title="Module">
        <div className="-mt-2">
          {MODULES.map((module) => (
            <Switch
              key={module.name}
              title={module.title}
              purpose={module.purpose}
              warning={
                differs(plan, module.name, isOn(module.name)) ? "Weicht vom Plan ab." : undefined
              }
              on={isOn(module.name)}
              onSwitch={(on) => setSwitched({ ...switched, [module.name]: on })}
            />
          ))}
        </div>
      </Section>
      <div className="flex flex-col gap-4">
        {!field && <Problem error={problem} />}
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-4">
          <p className="text-soft">{summary}</p>
          <div className="flex flex-wrap gap-3">
            {/* The answer has the API key, so nobody should leave before it is there. */}
            {!running && (
              <Link to="/customers" className={buttonClass("plain")}>
                Abbrechen
              </Link>
            )}
            <Button type="submit" look="dark" busy={running !== undefined}>
              {running ? "Kunde wird angelegt …" : "Kunde anlegen"}
            </Button>
          </div>
        </div>
      </div>
    </form>
  );
}

function Added({ tenant, apiKey }: { tenant: TenantView; apiKey: string | null }) {
  const owner = tenant.users[0];
  return (
    <div className="flex max-w-190 flex-col gap-8">
      <Arrival>
        <p className="text-[1.0625rem]">
          {tenant.company} ist angelegt. {owner?.name || owner?.email} kann sich am Connector
          anmelden, sieht dort aber noch keine eigenen Templates.
        </p>
      </Arrival>
      {apiKey && (
        <Section title="API-Key">
          <NewApiKey>{apiKey}</NewApiKey>
        </Section>
      )}
      <Section title="Nächster Schritt: das Bundle">
        <p className="text-soft">Auf der Konsole, sobald das Design steht:</p>
        <Copyable>{`bin/onboard ${tenant.name} ${owner?.email}`}</Copyable>
      </Section>
      <Link to="/customers" className={`${buttonClass("dark")} self-start`}>
        Zu den Kunden
      </Link>
    </div>
  );
}
