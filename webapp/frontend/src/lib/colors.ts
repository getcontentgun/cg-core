/** Where the CSS of a bundle has the color of its cards, and the one that stands out on them. */
const GROUNDS = ["color-background", "surface", "ground", "color-surface"];
const ACCENTS = ["color-accent", "emphasis", "color-quote-mark", "color-headline"];

type Colors = Record<string, string>;

const first = (colors: Colors, names: string[]) =>
  names.map((name) => colors[name]).find((color) => color !== undefined);

function isLight(color = ""): boolean {
  const digits = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(color)?.[1];
  const channels = (digits?.length === 3 ? digits.replace(/./g, "$&$&") : digits)?.match(/../g);
  const [red = 0, green = 0, blue = 0] = (channels ?? []).map((channel) => parseInt(channel, 16));
  return 0.299 * red + 0.587 * green + 0.114 * blue > 150;
}

/** The two colors that stand for a brand. A bundle that does not name the color of its cards, for
 * example because they have a gradient, is dark if its text is light. */
export const signOf = (colors: Colors) => ({
  ground:
    first(colors, GROUNDS) ??
    (isLight(colors["color-text"]) ? "var(--color-ink)" : "var(--color-white)"),
  accent: first(colors, ACCENTS) ?? "var(--color-control)",
});
