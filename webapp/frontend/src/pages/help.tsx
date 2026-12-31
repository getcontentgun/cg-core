import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router";
import type { BrandView } from "../api/schema";
import { commandOf, EXAMPLES, SETUPS, TOPICS } from "../lib/help";
import { cardsOf, carouselPromptOf } from "../lib/templates";
import { Choice } from "../ui/choice";
import { Copyable, CopyButton, Prompt } from "../ui/copy";
import { Loading, PageTitle, Problem, Section } from "../ui/layout";
import { Picture } from "../ui/picture";
import { useBrands } from "./brands";
import { useSession } from "./session";

/** Goes to the part of the page that the address names, also when a link names it again. */
function usePartOfPage() {
  const location = useLocation();
  useEffect(() => {
    const part = document.getElementById(location.hash.slice(1));
    part?.scrollIntoView();
    part?.focus({ preventScroll: true });
  }, [location]);
}

/** Everything that somebody needs until their first card. The brands only add examples to it, so it
 * is there without them, too. */
export function Help() {
  const { me } = useSession();
  const { hasApi, nested } = useBrands();
  usePartOfPage();
  return (
    <div className="flex max-w-190 flex-col gap-16">
      <div className="flex flex-col gap-10">
        <header className="flex flex-col gap-2">
          {!nested && <PageTitle>Hilfe</PageTitle>}
          <p className="text-soft">
            So erstellst du Karten und Karussells in deinem Design, direkt im Chat.
          </p>
        </header>
        {me.help_video && (
          // biome-ignore lint/a11y/useMediaCaption: What it says is on this page.
          <video
            src={me.help_video}
            controls
            preload="metadata"
            aria-label="Von der Verbindung zur ersten Karte"
            className="aspect-video w-full rounded-lg bg-ink"
          />
        )}
        <SetupSteps withVideo={me.help_video !== null} />
      </div>
      <Chat />
      <Carousel />
      {hasApi && <Api />}
    </div>
  );
}

function SetupSteps({ withVideo }: { withVideo: boolean }) {
  const [chosen, setChosen] = useState<keyof typeof SETUPS>("team");
  const { lead, steps } = SETUPS[chosen];
  return (
    <Section id="setup" title="Einmal einrichten">
      {withVideo && (
        <p className="-mt-3 text-soft">
          Das Video zeigt den ganzen Weg. Hier stehen die Schritte zum Kopieren.
        </p>
      )}
      <Choice
        label="Dein Plan bei Claude"
        options={[
          ["team", SETUPS.team.plan],
          ["personal", SETUPS.personal.plan],
        ]}
        chosen={chosen}
        onChoose={setChosen}
      />
      <p className="text-soft">{lead}</p>
      <ol className="mt-1 flex flex-col gap-6">
        {steps.map(({ title, text, copy }, place) => (
          <li key={title} className="flex gap-4">
            <span
              aria-hidden="true"
              className="w-7 shrink-0 font-display text-[1.0625rem] leading-snug font-medium text-accent"
            >
              {place + 1}
            </span>
            <div className="min-w-0">
              <h3 className="font-semibold">{title}</h3>
              <p className="mt-0.5 text-soft">{text}</p>
              {copy && (
                <div className="mt-2">
                  <Copyable>{copy}</Copyable>
                </div>
              )}
            </div>
          </li>
        ))}
      </ol>
    </Section>
  );
}

function Chat() {
  const { pages } = useBrands();
  return (
    <Section id="chat" title={TOPICS.chat}>
      <p className="-mt-3 text-soft">
        Schreib Claude einfach, was du brauchst. Beispiele zum Kopieren:
      </p>
      <ul className="border-t border-line">
        {EXAMPLES.map((example) => (
          <li
            key={example}
            className="flex min-h-14 items-center justify-between gap-4 border-b border-line py-2.5"
          >
            <span>{example}</span>
            <CopyButton text={example} />
          </li>
        ))}
      </ul>
      <p className="text-soft">
        Die Links zu den fertigen Dateien laufen nach einem Tag ab, lade sie also gleich herunter.
        Den Prompt zu jedem Template findest du unter{" "}
        <Link to={`${pages}/templates`}>Templates</Link>.
      </p>
    </Section>
  );
}

/** The example of the first brand that has one. */
function Carousel() {
  const { brands, error, reload } = useBrands();
  const brand = brands?.find(({ carousel }) => carousel);
  if (brands && !brand) {
    return null;
  }
  return (
    <Section id="carousel" title={TOPICS.carousel}>
      <p className="-mt-3 text-soft">
        Eine Titelfolie, beliebig viele Inhaltsfolien und eine Schlussfolie. Die Seitenzahlen setzt
        Claude.
      </p>
      {brand ? (
        <Example brand={brand} several={(brands?.length ?? 0) > 1} />
      ) : error ? (
        <Problem error={error} onRetry={reload} />
      ) : (
        <Loading />
      )}
    </Section>
  );
}

function Example({ brand, several }: { brand: BrandView; several: boolean }) {
  const { pictures } = useBrands();
  const { name, revision, carousel } = brand;
  const prompt = carouselPromptOf(brand, several ? name : undefined);
  const slides = (carousel?.slides ?? []).map((headline, place) => ({
    src: `${pictures}/slides/${name}/${place + 1}?revision=${revision}`,
    alt: `Folie ${place + 1}: ${headline}`,
  }));
  return (
    <>
      <ol className="grid grid-cols-[repeat(auto-fit,minmax(min(120px,100%),1fr))] gap-3">
        {slides.map(({ src, alt }) => (
          <li key={src}>
            <Picture
              src={src}
              alt={alt}
              format={carousel?.format ?? "1:1"}
              className="rounded-sm"
            />
          </li>
        ))}
      </ol>
      {prompt && <Prompt what="Prompt für das Karussell">{prompt}</Prompt>}
    </>
  );
}

function Api() {
  const { brands = [] } = useBrands();
  const template = brands
    .flatMap(cardsOf)
    .find(({ wants_photo, code_sample }) => !wants_photo && !code_sample);
  const command = template && commandOf(template);
  return (
    <Section id="api" title={TOPICS.api}>
      <p className="-mt-3 text-soft">
        Dieselben Templates für deine Workflows, zum Beispiel in n8n. Den Schlüssel bekommst du von
        uns.
      </p>
      {command && (
        <div className="flex items-start justify-between gap-4 border-y border-line py-4.5">
          {/* biome-ignore lint/a11y/noNoninteractiveTabindex: Its long lines scroll sideways. */}
          <pre tabIndex={0} className="min-w-0 overflow-x-auto font-mono text-sm leading-[1.7]">
            {command}
          </pre>
          <CopyButton text={command} what="Befehl" />
        </div>
      )}
    </Section>
  );
}
