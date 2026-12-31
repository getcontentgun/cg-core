import type { BrandView, Template } from "../api/schema";

interface Words {
  name: string;
  /** What it is for, in a few words below its picture. */
  purpose: string;
  /** The same on the page of the template. */
  lead: string;
  /** What to ask for in the chat, after "Erstelle mit ContentGun". */
  order: string;
}

/** In the order in which they are shown. A template that is not here shows its own words. */
const CARDS: Record<string, Words> = {
  card: {
    name: "Karte",
    purpose: "Eine Aussage, ein Tipp oder eine Ankündigung",
    lead: "Für eine Aussage, einen Tipp oder eine Ankündigung, ohne Bild.",
    order: "eine Karte",
  },
  "card-image": {
    name: "Karte mit Bild",
    purpose: "Eine Aussage mit deinem Foto",
    lead: "Für eine Aussage mit Foto.",
    order: "eine Karte mit diesem Foto",
  },
  "card-photo": {
    name: "Nur Foto",
    purpose: "Ein Foto, das für sich spricht",
    lead: "Für ein Foto, das für sich spricht, ohne Text.",
    order: "eine Karte nur mit diesem Foto",
  },
  "card-people": {
    name: "Personenkarte",
    purpose: "Ein Mensch mit Foto, Name und Rolle",
    lead: "Für einen Menschen mit Foto, Name und Rolle oder Firma.",
    order: "eine Personenkarte mit diesem Foto",
  },
  "card-speaker": {
    name: "Speaker-Karte",
    purpose: "Ein Vortrag und wer ihn hält",
    lead: "Für einen Vortrag: Porträt, Name, Firma und Titel des Vortrags.",
    order: "eine Speaker-Karte mit diesem Porträt",
  },
  "card-countdown": {
    name: "Countdown",
    purpose: "Die Tage bis zum nächsten Event",
    lead: "Für die Tage bis zum nächsten Event, mit den Speakern.",
    order: "einen Countdown",
  },
  "card-sponsor": {
    name: "Sponsorenkarte",
    purpose: "Der Dank an einen Sponsor oder Partner",
    lead: "Für den Dank an einen Sponsor oder Partner, mit seinem Logo.",
    order: "eine Sponsorenkarte mit diesem Logo",
  },
  "card-dark": {
    name: "Karte dunkel",
    purpose: "Wie die Karte, auf dunklem Grund",
    lead: "Wie die Karte, auf dunklem Grund.",
    order: "eine dunkle Karte",
  },
  quote: {
    name: "Zitat",
    purpose: "Kundenstimmen und Bewertungen",
    lead: "Für Kundenstimmen, Bewertungen und Zitate.",
    order: "eine Zitatkarte",
  },
  code: {
    name: "Code",
    purpose: "Ein paar Zeilen Code",
    lead: "Für ein paar Zeilen Code mit Überschrift und Dateiname.",
    order: "eine Karte mit diesem Code",
  },
  moment: {
    name: "Moment",
    purpose: "Ein Bild mit kurzer Bildunterschrift",
    lead: "Für ein Bild, das im Mittelpunkt steht, mit einer kurzen Bildunterschrift.",
    order: "einen Moment mit diesem Foto",
  },
  "video-thumbnail": {
    name: "Video-Thumbnail",
    purpose: "Das Vorschaubild für ein Video",
    lead: "Das Vorschaubild für ein Video.",
    order: "ein Video-Thumbnail mit diesem Foto",
  },
};
const SLIDES: Record<string, Words> = {
  "carousel-cover": {
    name: "Titelfolie",
    purpose: "Thema und Aufhänger",
    lead: "Die erste Folie eines Karussells, mit Thema und Aufhänger.",
    order: "die Titelfolie für ein Karussell",
  },
  "carousel-content": {
    name: "Inhaltsfolie",
    purpose: "Ein Gedanke pro Folie",
    lead: "Die Folien in der Mitte eines Karussells, mit einem Gedanken pro Folie.",
    order: "eine Inhaltsfolie für ein Karussell",
  },
  "carousel-closing": {
    name: "Schlussfolie",
    purpose: "Fazit mit Frage oder Aufruf",
    lead: "Die letzte Folie eines Karussells, mit einem Fazit und einer Frage oder einem Aufruf.",
    order: "die Schlussfolie für ein Karussell",
  },
};

const LABELS: Record<string, string> = {
  headline: "Überschrift",
  subline: "Unterzeile",
  body: "Text",
  cta: "Aufruf",
  quote: "Zitat",
  author: "Name",
  role: "Rolle oder Firma",
  topic: "Thema",
  handle: "Handle",
  highlight: "Hervorhebung",
  theme: "Farbvariante",
  filename: "Dateiname",
  pill: "Label",
  date: "Datum",
  number: "Zahl",
  note: "Hinweis",
  badge: "Sticker",
  kicker: "Dachzeile",
  source: "Quelle",
};
const COLORS: Record<string, string> = {
  red: "Rot",
  dark: "Dunkel",
  light: "Hell",
  black: "Schwarz",
  white: "Weiß",
  blue: "Blau",
  green: "Grün",
  yellow: "Gelb",
  orange: "Orange",
  pink: "Pink",
  magenta: "Magenta",
  lilac: "Lila",
  lime: "Lime",
};

/** Claude numbers the slides, and nobody needs the others to begin with. */
const DETAILS = ["pagination", "icon_color", "focus_x", "focus_y"];
/** The handle is the same on every card. */
const NOT_IN_PROMPT = [...DETAILS, "handle"];

const wordsOf = ({ name }: Template): Words | undefined => CARDS[name] ?? SLIDES[name];
const labelOf = (field: string) => LABELS[field] ?? field;

export const nameOf = (template: Template) => wordsOf(template)?.name ?? template.name;
export const leadOf = (template: Template) => wordsOf(template)?.lead;

export function purposeOf(template: Template): string | undefined {
  const purpose = wordsOf(template)?.purpose;
  const withIcon = template.name === "carousel-content" && template.accepts_icon;
  return withIcon ? `${purpose}, auch mit Icon` : purpose;
}

export const isSlide = ({ name }: Template) => name in SLIDES;

/** The templates of a brand that are cards of their own. */
export function cardsOf({ templates }: BrandView): Template[] {
  const order = Object.keys(CARDS);
  const placeOf = ({ name }: Template) => (name in CARDS ? order.indexOf(name) : order.length);
  return templates
    .filter((template) => !isSlide(template))
    .sort((one, other) => placeOf(one) - placeOf(other));
}

/** Those that make a carousel. */
const slidesOf = ({ templates }: BrandView): Template[] =>
  Object.keys(SLIDES).flatMap((wanted) => templates.filter(({ name }) => name === wanted));

/** The parts of the page with the templates of a brand, by the end of their address. */
export const partsOf = (brand: BrandView) =>
  [
    { id: "cards", title: "Karten", templates: cardsOf(brand) },
    { id: "carousel", title: "Karussell", templates: slidesOf(brand) },
  ].filter(({ templates }) => templates.length > 0);

const sampleOf = ({ samples }: Template, field: string) =>
  NOT_IN_PROMPT.includes(field) ? "" : (samples[field] ?? "").trim();

/** The text that makes what the picture of a template shows. A customer with several brands names
 * the bundle, so that Claude takes the templates from there. */
export function promptOf(template: Template, bundle?: string): string {
  const { name, fields, code_sample } = template;
  const order = wordsOf(template)?.order ?? `eine Karte mit der Vorlage ${name}`;
  const texts = fields
    .filter((field) => sampleOf(template, field))
    .map((field) => `${labelOf(field)}: ${sampleOf(template, field)}`);
  return [
    named(`Erstelle mit ContentGun ${order}.`, bundle),
    ...texts,
    ...(code_sample ? [`\n${code_sample.code.trim()}`] : []),
  ].join("\n");
}

const named = (prompt: string, bundle?: string) =>
  bundle ? prompt.replace("mit ContentGun", `mit ContentGun und den Vorlagen ${bundle}`) : prompt;

/** The prompt for the example carousel of a brand: its own text, or one made of its first and its
 * last slide. */
export function carouselPromptOf({ carousel }: BrandView, bundle?: string): string | undefined {
  const [first, last] = [carousel?.slides[0], carousel?.slides.at(-1)];
  if (carousel?.prompt) {
    return named(carousel.prompt, bundle);
  }
  if (!first || !last) {
    return undefined;
  }
  return [
    named("Erstelle mit ContentGun ein Karussell.", bundle),
    `Titelfolie: ${first}`,
    "Dazwischen drei Inhaltsfolien, die Texte schreibst du selbst.",
    `Schlussfolie: ${last}`,
    "Gib es mir auch als PDF.",
  ].join("\n");
}

/** The picture on this one is a logo, although nothing but its name says so. */
const takesLogo = ({ name }: Template) => name === "card-sponsor";

/** What to do before the prompt is sent, if it speaks of a picture. */
export function beforePromptOf(template: Template): string | undefined {
  if (takesLogo(template)) {
    return "Logo als SVG, PNG oder JPEG in den Chat legen, dann:";
  }
  return template.wants_photo ? "Foto in den Chat legen, dann:" : undefined;
}

/** The parts of the prompt that a card can do without. */
export const omittableOf = (template: Template) =>
  template.fields
    .filter((field) => sampleOf(template, field) && !template.required.includes(field))
    .map(labelOf);

/** What a card can have besides what is in the prompt. */
export function optionalOf(template: Template): string[] {
  const { fields, required } = template;
  return [
    ...pictureOf(template),
    ...fields
      .filter((field) => !required.includes(field) && !DETAILS.includes(field))
      .filter((field) => !sampleOf(template, field))
      .flatMap((field) => optionOf(template, field)),
  ];
}

function pictureOf(template: Template): string[] {
  const { accepts_icon, accepts_image, wants_photo, icons, fields } = template;
  if (takesLogo(template)) {
    return [];
  }
  const kinds = [];
  if (accepts_icon) {
    kinds.push(
      icons.length ? `Icon aus deinem Set (${icons.length} zur Auswahl)` : "Icon als SVG-Datei",
    );
  }
  if (accepts_image && !wants_photo) {
    kinds.push(fields.includes("author") ? "Porträtfoto" : "Foto");
  }
  return kinds.length ? [kinds.join(" oder ")] : [];
}

function optionOf({ themes, defaults, samples }: Template, field: string): string[] {
  if (field === "theme") {
    const others = themes.filter((theme) => theme !== defaults.theme);
    const names = others.map((theme) => COLORS[theme] ?? theme);
    return names.length ? [`Farbvariante ${names.join(" oder ")}`] : [];
  }
  if (field === "handle" && samples.handle) {
    return [`Handle (z. B. ${samples.handle})`];
  }
  if (field === "highlight") {
    return ["Hervorhebung (Wörter der Überschrift in der Akzentfarbe)"];
  }
  return [labelOf(field)];
}

/** The first format is the one that a prompt gets when it names none. */
export function formatChoiceOf({ formats: [usual, ...others] }: Template): string {
  return others.length ? `${usual}, auf Wunsch ${others.join(" oder ")}` : `${usual}`;
}

/** The format of the picture among others: all cards look alike there, and all slides. */
export function overviewFormatOf(template: Template): string {
  const wanted = isSlide(template) ? "1:1" : "4:5";
  return template.formats.includes(wanted) ? wanted : (template.formats[0] ?? wanted);
}

/** A brand without a title has the name of its bundle, written out: Acme Events. */
export const spelledOut = (bundle: string) =>
  bundle
    .split("-")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
