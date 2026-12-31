import { useState } from "react";
import { call } from "../../api/client";
import { useRemote } from "../../api/hooks";
import type { Bundle } from "../../api/schema";
import { count } from "../../lib/format";
import { differs, MODULES, type Module } from "../../lib/plans";
import { BrandSign } from "../../ui/brand-sign";
import { Button } from "../../ui/button";
import { Copyable } from "../../ui/copy";
import { Confirm } from "../../ui/dialog";
import { Select } from "../../ui/field";
import { Loading, NewApiKey, Problem, Saved, Section } from "../../ui/layout";
import { useSaved } from "../../ui/moment";
import { Switch } from "../../ui/switch";
import { useCustomer } from "./customer";

export function Setup() {
  const { tenant } = useCustomer();
  return (
    <div className="grid items-start gap-x-16 gap-y-10 xl:grid-cols-2">
      <Bundles />
      <div className="flex flex-col gap-10">
        <Modules />
        {tenant.modules.includes("api") && <ApiKey />}
        <Lock />
      </div>
    </div>
  );
}

function Bundles() {
  const { name } = useCustomer().tenant;
  const { data, error, reload } = useRemote(() =>
    call("GET /api/tenants/{name}/bundles", { path: { name } }),
  );
  return (
    <Section title="Marken und Templates">
      {data ? (
        <BundleChoice found={data} />
      ) : error ? (
        <Problem error={error} onRetry={reload} />
      ) : (
        <Loading />
      )}
    </Section>
  );
}

function BundleChoice({ found }: { found: Bundle[] }) {
  const { tenant, running, make, problemOf } = useCustomer();
  const [chosen, setChosen] = useState(tenant.bundles);
  const [picked, setPicked] = useState(tenant.default_template);
  const [saved, setSaved] = useSaved();

  // The Default-Bundle is for tenants without one of their own, so it is no choice to offer.
  const offered = found.filter(({ name, builtin }) => !builtin || tenant.bundles.includes(name));
  const lost = tenant.bundles.filter((name) => found.every((bundle) => bundle.name !== name));
  const templates = offered
    .filter(({ name }) => chosen.includes(name))
    .flatMap((bundle) => bundle.templates);
  const template = templates.find((id) => id === picked) ?? templates[0] ?? "";

  if (offered.length === 0 && lost.length === 0) {
    return (
      <>
        <p className="text-soft">
          Für diesen Kunden liegt noch kein Bundle im Bucket. Auf der Konsole, sobald das Design
          steht:
        </p>
        <Copyable>{`bin/onboard ${tenant.name} ${tenant.users[0]?.email ?? "<E-Mail>"}`}</Copyable>
      </>
    );
  }

  function toggle(name: string, on: boolean) {
    setSaved(false);
    setChosen(on ? [...chosen, name] : chosen.filter((entry) => entry !== name));
  }

  async function save() {
    setSaved(false);
    const given = {
      path: { name: tenant.name },
      body: { bundles: chosen, default_template: template },
    };
    setSaved(await make("bundles", () => call("PUT /api/tenants/{name}/bundles", given)));
  }

  return (
    <>
      {tenant.bundles.length === 0 && (
        <p className="text-soft">
          Noch ist nichts freigeschaltet. Bis dahin sieht der Kunde alle seine Bundles und dazu das
          Default-Bundle.
        </p>
      )}
      <div className="-mt-2">
        {[...offered, ...lost.map((name) => ({ name, colors: {}, templates: null }))].map(
          (bundle) => (
            <label
              key={bundle.name}
              className="flex min-h-13 cursor-pointer items-center gap-3.5 border-b border-line py-1"
            >
              <input
                type="checkbox"
                checked={chosen.includes(bundle.name)}
                onChange={(event) => toggle(bundle.name, event.target.checked)}
                className="size-5 shrink-0 accent-accent"
              />
              <BrandSign colors={bundle.colors} />
              <span className="grow font-medium wrap-anywhere">{bundle.name}</span>{" "}
              {bundle.templates ? (
                <span className="text-right text-muted">
                  {count(bundle.templates.length, "Template", "Templates")}
                </span>
              ) : (
                <span className="text-right text-warning">Fehlt im Bucket</span>
              )}
            </label>
          ),
        )}
      </div>
      <Select
        label="Default-Template"
        className="max-w-90"
        value={template}
        disabled={templates.length === 0}
        onChange={(event) => {
          setSaved(false);
          setPicked(event.target.value);
        }}
      >
        {templates.map((id) => (
          <option key={id}>{id}</option>
        ))}
      </Select>
      <Problem error={problemOf("bundles")} />
      <div className="flex flex-wrap items-center gap-4">
        <Button
          look="dark"
          onClick={save}
          busy={running === "bundles"}
          disabled={running !== undefined || template === ""}
        >
          {running === "bundles" ? "Wird gespeichert …" : "Speichern"}
        </Button>
        <Saved shown={saved} />
        {template === "" && (
          <span className="text-sm text-muted">Mindestens eine Marke muss an sein.</span>
        )}
      </div>
    </>
  );
}

function Modules() {
  const { tenant, plan, running, make, problemOf } = useCustomer();
  const [asking, setAsking] = useState(false);
  const change = (module: Module, on: boolean) => {
    const given = { path: { name: tenant.name, module }, body: { on } };
    make(module, () => call("PUT /api/tenants/{name}/modules/{module}", given));
  };
  return (
    <Section title="Module">
      <div className="-mt-2">
        {MODULES.map((module) => {
          const on = tenant.modules.includes(module.name);
          return (
            <Switch
              key={module.name}
              title={module.title}
              purpose={module.purpose}
              warning={differs(plan, module.name, on) ? "Weicht vom Plan ab." : undefined}
              on={on}
              busy={running === module.name}
              disabled={running !== undefined}
              onSwitch={(wanted) =>
                module.name === "publish" && !wanted ? setAsking(true) : change(module.name, wanted)
              }
            />
          );
        })}
      </div>
      {MODULES.map(({ name }) => (
        <Problem key={name} error={problemOf(name)} />
      ))}
      {asking && (
        <Confirm
          title="Publish ausschalten?"
          yes="Ausschalten"
          onYes={() => change("publish", false)}
          onClose={() => setAsking(false)}
        >
          <p>Geplante Posts gehen dann nicht raus. Der Kunde bekommt dazu eine Mail.</p>
        </Confirm>
      )}
    </Section>
  );
}

function ApiKey() {
  const { tenant, running, make, problemOf } = useCustomer();
  const [key, setKey] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const replace = () => {
    setKey(null);
    make("key", async () => {
      const made = await call("POST /api/tenants/{name}/key", { path: { name: tenant.name } });
      setKey(made.key);
      return made.tenant;
    });
  };
  return (
    <Section title="API-Key">
      {key ? (
        <NewApiKey>{key}</NewApiKey>
      ) : (
        <>
          <p className="text-soft">
            {tenant.has_key
              ? "Der Kunde hat einen API-Key. Noch einmal anzeigen lässt er sich nicht."
              : "Der Kunde hat noch keinen API-Key."}
          </p>
          <Problem error={problemOf("key")} />
          <Button
            className="self-start"
            busy={running === "key"}
            disabled={running !== undefined}
            onClick={() => (tenant.has_key ? setAsking(true) : replace())}
          >
            {tenant.has_key ? "Neuen API-Key erzeugen" : "API-Key erzeugen"}
          </Button>
        </>
      )}
      {asking && (
        <Confirm
          title="Neuen API-Key erzeugen?"
          yes="Erzeugen"
          onYes={replace}
          onClose={() => setAsking(false)}
        >
          <p>Der alte gilt dann sofort nicht mehr, auch nicht in laufenden Workflows.</p>
        </Confirm>
      )}
    </Section>
  );
}

function Lock() {
  const { tenant, running, make, problemOf } = useCustomer();
  const [asking, setAsking] = useState(false);
  const locked = tenant.status === "locked";
  const effect =
    "Niemand aus dem Team kann sich mehr anmelden, und der API-Key gilt nicht mehr. Geplante Posts gehen nicht raus, der Kunde bekommt dazu eine Mail. Die Daten bleiben erhalten.";
  const change = (wanted: boolean) => {
    const given = { path: { name: tenant.name }, body: { locked: wanted } };
    make("lock", () => call("PUT /api/tenants/{name}/lock", given));
  };
  return (
    <Section title={locked ? "Kunde ist gesperrt" : "Kunde sperren"}>
      <p className="-mt-1 text-soft">
        {locked
          ? "Alle Daten sind noch da. Nach dem Entsperren geht alles weiter wie vorher."
          : effect}
      </p>
      <Problem error={problemOf("lock")} />
      <Button
        look={locked ? "plain" : "danger"}
        className="self-start"
        busy={running === "lock"}
        disabled={running !== undefined}
        onClick={() => (locked ? change(false) : setAsking(true))}
      >
        {locked ? "Entsperren" : "Sperren"}
      </Button>
      {asking && (
        <Confirm
          title={`${tenant.company || tenant.name} sperren?`}
          yes="Sperren"
          onYes={() => change(true)}
          onClose={() => setAsking(false)}
        >
          <p>{effect}</p>
        </Confirm>
      )}
    </Section>
  );
}
