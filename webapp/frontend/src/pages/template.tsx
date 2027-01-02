import { type ReactNode, useState } from "react";
import { Link, useParams } from "react-router";
import type { BrandView, Template } from "../api/schema";
import {
  beforePromptOf,
  formatChoiceOf,
  isSlide,
  leadOf,
  nameOf,
  omittableOf,
  optionalOf,
  promptOf,
  videoWordsOf,
} from "../lib/templates";
import { Choice } from "../ui/choice";
import { Prompt } from "../ui/copy";
import { BackLink, Loading, PageTitle, Problem, Row, useArrival } from "../ui/layout";
import { Picture } from "../ui/picture";
import { useBrands } from "./brands";
import { NotFound } from "./not-found";
import { usePictureOf } from "./templates";

/** One template, with everything that it takes to use it. */
export function TemplatePage() {
  const { brands, error, reload, nested } = useBrands();
  const params = useParams();
  if (!brands) {
    return error ? <Problem error={error} onRetry={reload} /> : <Loading />;
  }
  const brand = brands.find(({ name }) => name === params.bundle);
  const template = brand?.templates.find(({ name }) => name === params.template);
  if (!brand || !template) {
    return nested ? <p className="text-soft">Dieses Template gibt es nicht.</p> : <NotFound />;
  }
  return <Page key={template.id} brand={brand} template={template} />;
}

function Page({ brand, template }: { brand: BrandView; template: Template }) {
  const { brands = [], hasApi, pages } = useBrands();
  const pictureOf = usePictureOf(brand);
  const { formats, description, is_video } = template;
  const [format = "", setFormat] = useState(formats[0]);
  const several = brands.length > 1;
  const name = nameOf(template);
  const lead = leadOf(template);
  const omittable = omittableOf(template);
  const optional = optionalOf(template);
  const video = videoWordsOf(template);
  return (
    <>
      <BackLink to={several ? `${pages}/templates/${brand.name}` : `${pages}/templates`}>
        {several ? `Alle Templates von ${brand.title}` : "Alle Templates"}
      </BackLink>
      <div className="-mt-3 flex flex-wrap items-start gap-x-16 gap-y-10 wide:-mt-4">
        <div className="flex max-w-115 grow basis-75 flex-col gap-3">
          <Picture
            src={pictureOf(template, format)}
            format={format}
            alt={`Vorschau: ${name}`}
            className="rounded-lg"
          />
          {formats.length > 1 && (
            <Choice
              label="Format"
              options={formats.map((entry) => [entry, entry])}
              chosen={format}
              onChoose={setFormat}
            />
          )}
        </div>
        <div className="flex min-w-0 grow basis-90 flex-col gap-7">
          <header className="flex flex-col gap-2">
            <Title>{name}</Title>
            <p lang={lead ? undefined : "en"} className="text-soft">
              {lead ?? description}
            </p>
          </header>
          <Part title="Prompt für den Chat">
            <Prompt before={beforePromptOf(template)} what="Prompt">
              {promptOf(template, several ? brand.name : undefined)}
            </Prompt>
            {isSlide(template) && brand.carousel && (
              <p className="mt-4 text-soft">
                Den Prompt für ein ganzes Karussell findest du in der{" "}
                <Link to={`${pages}/help#carousel`}>Hilfe</Link>.
              </p>
            )}
            {is_video && (
              <p className="mt-4 text-soft">
                Geschnitten wird mit dem Videoeditor auf deinem Mac, nicht über den Connector.
              </p>
            )}
          </Part>
          <Part title={is_video ? "Was drin ist" : "Was noch geht"}>
            <dl>
              {video && <Row title="Immer dabei">{video.always}</Row>}
              {video && <Row title="Dazunehmen">{video.extras}</Row>}
              {omittable.length > 0 && <Row title="Weglassen">{omittable.join(", ")}</Row>}
              {optional.length > 0 && <Row title="Dazunehmen">{optional.join(", ")}</Row>}
              <Row title="Format">{formatChoiceOf(template)}</Row>
              {hasApi && !is_video && <Row title="Name für die API">{template.id}</Row>}
            </dl>
          </Part>
        </div>
      </div>
    </>
  );
}

/** For the admin it stands below the name of the customer, which is the heading of the page. */
function Title({ children }: { children: string }) {
  const { nested } = useBrands();
  const ref = useArrival<HTMLHeadingElement>();
  return nested ? (
    <h2 ref={ref} tabIndex={-1} className="font-display text-xl font-medium wrap-anywhere">
      {children}
    </h2>
  ) : (
    <PageTitle>{children}</PageTitle>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="mb-3 text-[1.0625rem] font-semibold">{title}</h2>
      {children}
    </section>
  );
}
