import { describe, expect, it } from "vitest";
import type { Template } from "../api/schema";
import { signOf } from "../lib/colors";
import { commandOf } from "../lib/help";
import { initialsOf } from "../lib/names";
import {
  beforePromptOf,
  carouselPromptOf,
  formatChoiceOf,
  omittableOf,
  optionalOf,
  overviewFormatOf,
  promptOf,
  purposeOf,
  spelledOut,
} from "../lib/templates";
import { brand, QUOTE, template, VIDEO } from "./samples";

const CODE = template("acme/code", {
  fields: ["headline", "filename"],
  samples: { headline: "Eine Karte", filename: "render.py" },
  code_sample: {
    code: "def render():\n    return 1\n",
    language: "python",
    line_numbers: true,
    highlight_lines: [],
  },
});

describe("the prompt of a template", () => {
  it("has the texts of its picture, but no handle and no page number", () => {
    expect(promptOf(QUOTE).split("\n")).toEqual([
      "Erstelle mit ContentGun eine Zitatkarte.",
      "Überschrift: Vier Stunden pro Woche gespart",
      "Zitat: Kein Beitrag geht mehr in die dritte Runde.",
      "Name: Maria Beispiel",
      "Rolle oder Firma: Leiterin Marketing",
    ]);
  });

  it("ends with the code, after an empty line", () => {
    expect(promptOf(CODE)).toMatch(/\nDateiname: render\.py\n\ndef render\(\):\n {4}return 1$/);
  });

  it("names a template that has no German words, and a field without them", () => {
    const poster = template("acme/poster", { fields: ["claim"], samples: { claim: "Neu" } });
    expect(promptOf(poster, "acme")).toBe(
      "Erstelle mit ContentGun und den Vorlagen acme eine Karte mit der Vorlage poster.\nclaim: Neu",
    );
  });

  it("names the template of a video, whose words nobody has to know", () => {
    const asked = "mit dem Template acme/talking-head.\nTitel: Gute Vorlagen sparen Zeit";
    expect(promptOf(VIDEO, "acme")).toBe(
      `Mach aus meiner neuesten Aufnahme ein fertiges Video ${asked}`,
    );
    expect(promptOf({ ...VIDEO, name: "interview" })).toBe(
      `Mach aus meiner neuesten Aufnahme ein Video ${asked}`,
    );
  });

  it.each([
    [template("acme/card"), undefined],
    [VIDEO, "Rohaufnahme in den Ordner „Videos“ legen, dann:"],
    [template("acme/card-image", { wants_photo: true }), "Foto in den Chat legen, dann:"],
    [
      template("acme/card-sponsor", { wants_photo: true }),
      "Logo als SVG, PNG oder JPEG in den Chat legen, dann:",
    ],
  ])("says what comes before it", (given, before) => {
    expect(beforePromptOf(given)).toBe(before);
  });
});

describe("the prompt of a carousel", () => {
  const promptWith = (changes: object, bundle?: string) => {
    const { carousel } = brand("acme");
    return carouselPromptOf(
      brand("acme", { carousel: carousel && { ...carousel, ...changes } }),
      bundle,
    );
  };

  it("is the one of the brand", () => {
    expect(promptWith({ prompt: "Erstelle mit ContentGun zwei Folien." }, "acme")).toBe(
      "Erstelle mit ContentGun und den Vorlagen acme zwei Folien.",
    );
  });

  it("is made of the first and the last slide if the brand has none", () => {
    expect(promptWith({ prompt: null })?.split("\n")).toEqual([
      "Erstelle mit ContentGun ein Karussell.",
      "Titelfolie: Drei Gewohnheiten",
      "Dazwischen drei Inhaltsfolien, die Texte schreibst du selbst.",
      "Schlussfolie: Klein anfangen",
      "Gib es mir auch als PDF.",
    ]);
    expect(promptWith({ prompt: null, slides: [] })).toBeUndefined();
  });
});

describe("what a template can do besides", () => {
  const choice = (changes: Partial<Template>) =>
    optionalOf(template("acme/card", { fields: [], ...changes }));

  it("leaves out what is in the prompt and not required", () => {
    expect(omittableOf(template("acme/card"))).toEqual(["Unterzeile"]);
  });

  it.each([
    [{ accepts_image: true }, "Foto"],
    [{ accepts_image: true, fields: ["author"], samples: { author: "Kim" } }, "Porträtfoto"],
    [{ accepts_icon: true }, "Icon als SVG-Datei"],
    [
      { accepts_icon: true, accepts_image: true, icons: ["phone", "heart"] },
      "Icon aus deinem Set (2 zur Auswahl) oder Foto",
    ],
    [{ fields: ["handle"], samples: { handle: "@acme" } }, "Handle (z. B. @acme)"],
    [
      { fields: ["highlight"], samples: {} },
      "Hervorhebung (Wörter der Überschrift in der Akzentfarbe)",
    ],
    [
      { fields: ["theme"], themes: ["light", "dark", "sand"], defaults: { theme: "light" } },
      "Farbvariante Dunkel oder sand",
    ],
  ])("offers %j", (changes, words) => {
    expect(choice(changes)).toEqual([words]);
  });

  it.each([
    [{ accepts_image: true, wants_photo: true }],
    [{ fields: ["theme"], themes: ["light"], defaults: { theme: "light" } }],
    [{ fields: ["pagination", "icon_color", "focus_x", "focus_y"], samples: {} }],
  ])("offers nothing for %j", (changes) => {
    expect(choice(changes)).toEqual([]);
  });

  it("offers no photo where a logo goes", () => {
    expect(optionalOf(template("acme/card-sponsor", { fields: [], accepts_image: true }))).toEqual(
      [],
    );
  });

  it("names icons only where there can be any", () => {
    const slide = template("acme/carousel-content");
    expect(purposeOf(slide)).toBe("Ein Gedanke pro Folie");
    expect(purposeOf({ ...slide, accepts_icon: true })).toBe(
      "Ein Gedanke pro Folie, auch mit Icon",
    );
  });
});

describe("the format", () => {
  it.each([
    [["4:5"], "4:5"],
    [["9:16", "4:5", "1:1"], "9:16, auf Wunsch 4:5 oder 1:1"],
  ])("of %j", (formats, words) => {
    expect(formatChoiceOf(template("acme/card", { formats }))).toBe(words);
  });

  it("of a picture is the same for all templates of a kind, if they have it", () => {
    const all = { formats: ["9:16", "4:5", "1:1"] };
    expect(overviewFormatOf(template("acme/card", all))).toBe("4:5");
    expect(overviewFormatOf(template("acme/carousel-cover", all))).toBe("1:1");
    expect(overviewFormatOf(template("acme/video-thumbnail", all))).toBe("9:16");
    expect(overviewFormatOf(template("acme/card", { formats: ["9:16"] }))).toBe("9:16");
  });
});

it("quotes the text of a command for the shell", () => {
  const card = template("acme/card", { samples: { headline: `Rock 'n' "Roll"` } });
  expect(commandOf(card).split("\n")[3]).toBe(
    String.raw`  -d '{"template": "acme/card", "headline": "Rock '\''n'\'' \"Roll\""}' \ `.trimEnd(),
  );
});

describe("the colors of a brand", () => {
  it.each([
    [{ "color-background": "#112233", "color-accent": "#aabbcc" }, "#112233", "#aabbcc"],
    [{ surface: "#112233", emphasis: "#aabbcc" }, "#112233", "#aabbcc"],
    [{ "color-text": "#fff" }, "var(--color-ink)", "var(--color-control)"],
    [{ "color-text": "#1a1a1a" }, "var(--color-white)", "var(--color-control)"],
    [{}, "var(--color-white)", "var(--color-control)"],
  ])("of %j", (colors: Record<string, string>, ground, accent) => {
    expect(signOf(colors)).toEqual({ ground, accent });
  });
});

it.each([
  ["Maria Beispiel", "MB"],
  ["Maria Anna  Beispiel ", "MB"],
  ["Maria", "Ma"],
  ["maria@acme.example", "ma"],
])("shortens %j to two letters", (name, initials) => {
  expect(initialsOf(name)).toBe(initials);
});

it("writes the name of a bundle out", () => {
  expect(spelledOut("acme-events")).toBe("Acme Events");
});
