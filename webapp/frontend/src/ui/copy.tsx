import type { ReactNode } from "react";
import { CopiedIcon, CopyIcon } from "./icons";
import { useMoment } from "./moment";

interface CopyButtonProps {
  text: string;
  /** What is copied, if a page has more than one text. */
  what?: string;
}

/** Puts a text on the clipboard and shows a check for a moment. */
export function CopyButton({ text, what }: CopyButtonProps) {
  const [copied, setCopied] = useMoment(2000);
  return (
    <button
      type="button"
      title="Kopieren"
      aria-label={what ? `${what} kopieren` : "Kopieren"}
      onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true))}
      className={`-my-2.5 -mr-3 inline-flex size-11 shrink-0 items-center justify-center rounded-lg ${
        copied ? "text-accent" : "text-muted hover:text-ink"
      }`}
    >
      {copied ? <CopiedIcon /> : <CopyIcon />}
      <span role="status" className="sr-only">
        {copied && "Kopiert"}
      </span>
    </button>
  );
}

/** Something to take along to another program, such as a key or a command. */
export function Copyable({ children }: { children: string }) {
  return (
    <div className="flex items-center gap-1">
      <code className="min-w-0 font-mono text-sm wrap-anywhere">{children}</code>
      <CopyButton text={children} />
    </div>
  );
}

interface PromptProps {
  /** What to do before the text is sent. */
  before?: ReactNode;
  what?: string;
  children: string;
}

/** A text for the chat, between two lines, as it is to be copied. */
export function Prompt({ before, what, children }: PromptProps) {
  return (
    <div className="flex items-start justify-between gap-4 border-y border-line py-4.5">
      <div className="min-w-0">
        {before && <p className="mb-2 text-sm text-muted">{before}</p>}
        <p className="leading-[1.65] whitespace-pre-wrap wrap-anywhere">{children}</p>
      </div>
      <CopyButton text={children} what={what} />
    </div>
  );
}
