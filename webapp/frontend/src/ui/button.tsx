import type { ComponentProps } from "react";
import { BusyIcon } from "./icons";

const SHAPE =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4.5 py-2 text-center font-medium aria-disabled:cursor-default aria-disabled:opacity-60";
const LOOKS = {
  dark: "bg-ink text-white hover:bg-ink-hover hover:text-white",
  plain: "border border-control bg-white text-ink hover:bg-hover",
  danger: "border border-danger bg-white text-danger hover:bg-hover",
  text: "px-0! text-accent hover:text-ink",
};

export type Look = keyof typeof LOOKS;

/** For a link that looks like a button. */
export const buttonClass = (look: Look) => `${SHAPE} ${LOOKS[look]}`;

export function Spinner() {
  return (
    <span className="inline-flex animate-spin">
      <BusyIcon />
    </span>
  );
}

interface ButtonProps extends ComponentProps<"button"> {
  look?: Look;
  /** What the button does is under way. */
  busy?: boolean;
}

/** Stays in the order of the keyboard while it is off, so that nobody loses their place. */
export function Button({
  look = "plain",
  busy = false,
  disabled = false,
  type = "button",
  className = "",
  onClick,
  children,
  ...rest
}: ButtonProps) {
  const off = busy || disabled;
  return (
    <button
      {...rest}
      type={type}
      aria-disabled={off || undefined}
      onClick={(event) => (off ? event.preventDefault() : onClick?.(event))}
      className={`${buttonClass(look)} ${className}`}
    >
      {busy && <Spinner />}
      {children}
    </button>
  );
}
