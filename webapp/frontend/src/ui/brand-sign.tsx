import { signOf } from "../lib/colors";

/** The colors of a brand, for the place in front of its name. */
export function BrandSign({ colors }: { colors: Record<string, string> }) {
  const { ground, accent } = signOf(colors);
  return (
    <span
      aria-hidden="true"
      style={{ backgroundImage: `linear-gradient(${ground} 75%, ${accent} 75%)` }}
      className="size-5 shrink-0 rounded-[5px] ring-1 ring-ink/15 ring-inset"
    />
  );
}
