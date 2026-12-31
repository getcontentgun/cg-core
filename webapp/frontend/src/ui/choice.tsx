import { Link } from "react-router";

const ROW = "flex flex-wrap gap-x-7 border-b border-line";
const ENTRY = "-mb-px flex min-h-11 items-center border-b-2 border-transparent px-1 text-ink";

interface ChoiceProps<T extends string> {
  label: string;
  /** What there is to choose from, with its words. */
  options: readonly (readonly [T, string])[];
  chosen: T;
  onChoose: (option: T) => void;
}

export function Choice<T extends string>({ label, options, chosen, onChoose }: ChoiceProps<T>) {
  return (
    // biome-ignore lint/a11y/useSemanticElements: A fieldset would have to be styled back into a row.
    <div role="group" aria-label={label} className={ROW}>
      {options.map(([option, title]) => (
        <button
          key={option}
          type="button"
          aria-pressed={option === chosen}
          onClick={() => onChoose(option)}
          className={`${ENTRY} aria-pressed:border-accent aria-pressed:font-semibold`}
        >
          {title}
        </button>
      ))}
    </div>
  );
}

interface LinkedChoiceProps {
  label: string;
  /** Addresses with their words. */
  links: readonly (readonly [string, string])[];
  current: string;
}

/** Looks the same, where each option has an address of its own. */
export function LinkedChoice({ label, links, current }: LinkedChoiceProps) {
  return (
    <nav aria-label={label} className={ROW}>
      {links.map(([to, title]) => (
        <Link
          key={to}
          to={to}
          aria-current={to === current ? "page" : undefined}
          className={`${ENTRY} aria-[current=page]:border-accent aria-[current=page]:font-semibold`}
        >
          {title}
        </Link>
      ))}
    </nav>
  );
}
