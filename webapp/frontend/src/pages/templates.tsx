import { Link, useParams } from "react-router";
import type { BrandView, Template } from "../api/schema";
import { listed } from "../lib/format";
import { nameOf, overviewFormatOf, partsOf, purposeOf } from "../lib/templates";
import { LinkedChoice } from "../ui/choice";
import { Loading, PageTitle, Problem, Section, usePartOfPage } from "../ui/layout";
import { Picture } from "../ui/picture";
import { useBrands } from "./brands";
import { NotFound } from "./not-found";

const HOW = "Öffne ein Template, kopiere den Prompt und setz im Chat deinen Text ein.";

/** All templates of a brand, by default of the current one. */
export function Templates() {
  const { brands, current, error, reload, nested } = useBrands();
  const { bundle = current?.name } = useParams();
  usePartOfPage(brands !== undefined);
  if (!brands) {
    return (
      <>
        {!nested && Boolean(error) && <PageTitle>Templates</PageTitle>}
        {error ? <Problem error={error} onRetry={reload} /> : <Loading />}
      </>
    );
  }
  const brand = brands.find(({ name }) => name === bundle);
  if (!brand) {
    return nested ? <p className="text-soft">Diese Marke gibt es nicht.</p> : <NotFound />;
  }
  return (
    <>
      {nested ? <CustomerHead brand={brand} /> : <Head brand={brand} />}
      {partsOf(brand).map(({ id, title, templates }) => (
        <TemplateGrid key={id} id={id} title={title} brand={brand} templates={templates} />
      ))}
    </>
  );
}

function Head({ brand }: { brand: BrandView }) {
  const { waiting } = useBrands();
  return (
    <header className="flex flex-col gap-2">
      <PageTitle key={brand.name}>{waiting ? "Templates" : brand.title}</PageTitle>
      {waiting && (
        <p className="text-soft">
          Dein eigenes Design ist noch in Arbeit. Bis dahin arbeitest du mit unseren neutralen
          Templates.
        </p>
      )}
      <p className="text-soft">{HOW}</p>
    </header>
  );
}

/** For the admin the heading is the customer, and the brands are here instead of in the menu. */
function CustomerHead({ brand }: { brand: BrandView }) {
  const { brands = [], waiting, pages } = useBrands();
  const addressOf = ({ name }: BrandView) => `${pages}/templates/${name}`;
  if (waiting) {
    return (
      <p className="text-soft">
        Für diesen Kunden ist noch kein eigenes Bundle freigeschaltet. Bis dahin sieht er das
        Default-Bundle.
      </p>
    );
  }
  return brands.length > 1 ? (
    <LinkedChoice
      label="Marken"
      links={brands.map((entry) => [addressOf(entry), entry.title])}
      current={addressOf(brand)}
    />
  ) : null;
}

interface TemplateGridProps {
  id: string;
  title: string;
  brand: BrandView;
  templates: Template[];
}

function TemplateGrid({ id, title, brand, templates }: TemplateGridProps) {
  return (
    <Section id={id} title={title}>
      <ul className="grid grid-cols-2 gap-x-4 gap-y-7 sm:grid-cols-[repeat(auto-fill,minmax(220px,1fr))] sm:gap-x-7 sm:gap-y-8">
        {templates.map((template) => (
          <TemplateCard key={template.id} brand={brand} template={template} />
        ))}
      </ul>
    </Section>
  );
}

function TemplateCard({ brand, template }: { brand: BrandView; template: Template }) {
  const { pages } = useBrands();
  const pictureOf = usePictureOf(brand);
  const format = overviewFormatOf(template);
  const purpose = purposeOf(template);
  return (
    <li className="relative flex flex-col gap-3">
      <Picture src={pictureOf(template, format)} format={format} alt="" className="rounded-md" />
      <div className="flex flex-col gap-0.5">
        <h3 className="text-[1rem] font-semibold">
          {/* Its area is the whole card, the picture included. */}
          <Link
            to={`${pages}/templates/${brand.name}/${template.name}`}
            className="text-ink after:absolute after:inset-0"
          >
            {nameOf(template)}
          </Link>
        </h3>
        <p lang={purpose ? undefined : "en"} className="text-sm text-soft">
          {purpose ?? template.description}
        </p>
        <p className="mt-1 text-xs text-muted">{listed(template.formats)}</p>
      </div>
    </li>
  );
}

/** The address of the picture of a template. With the revision in it the browser may keep it. */
export function usePictureOf({ name, revision }: BrandView) {
  const { pictures } = useBrands();
  return (template: Template, format: string) =>
    `${pictures}/previews/${name}/${template.name}/${format.replace(":", "x")}?revision=${revision}`;
}
