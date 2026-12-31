import { type ReactNode, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router";
import { explain } from "../api/explain";
import { Button } from "./button";
import { BackIcon } from "./icons";

/** Takes the focus when it appears, in place of what was there before. */
export function Arrival({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => ref.current?.focus(), []);
  return (
    <div ref={ref} tabIndex={-1}>
      {children}
    </div>
  );
}

interface PageTitleProps {
  children: string;
  /** For a page with a field to begin with. */
  leaveFocus?: boolean;
}

/** The heading of a page, also in the tab of the browser. It takes the focus after a click on a
 * link, because the link is gone, but not on the first page of a visit. */
export function PageTitle({ children, leaveFocus = false }: PageTitleProps) {
  const { key } = useLocation();
  const [arrived] = useState(key !== "default" && !leaveFocus);
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (arrived) {
      ref.current?.focus();
    }
  }, [arrived]);
  useEffect(() => {
    document.title = `${children} · ContentGun`;
  }, [children]);
  return (
    <h1 ref={ref} tabIndex={-1} className="font-display text-2xl font-medium wrap-anywhere">
      {children}
    </h1>
  );
}

export function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      className="-mt-2 inline-flex min-h-11 items-center gap-2 self-start text-soft hover:text-ink"
    >
      <BackIcon />
      {children}
    </Link>
  );
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4.5">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

/** Shows itself only if it takes a while. */
export function Loading() {
  return (
    <p role="status" className="animate-late text-muted">
      Wird geladen …
    </p>
  );
}

export function Problem({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (error === undefined) {
    return null;
  }
  const { text, said } = explain(error);
  return (
    <div role="alert" className="flex flex-col items-start gap-2">
      <p className="text-danger">{text}</p>
      {said && (
        <p lang="en" className="text-sm text-soft wrap-anywhere">
          {said}
        </p>
      )}
      {onRetry && (
        <Button onClick={onRetry} className="mt-1">
          Noch einmal versuchen
        </Button>
      )}
    </div>
  );
}

/** Something to take along to another program, such as a key or a command. */
export function Copyable({ children }: { children: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-x-5">
      <code className="min-w-0 font-mono text-sm wrap-anywhere">{children}</code>
      <Button
        look="text"
        onClick={() => navigator.clipboard.writeText(children).then(() => setCopied(true))}
      >
        <span role="status">{copied ? "Kopiert" : "Kopieren"}</span>
      </Button>
    </div>
  );
}

/** The only time that an API key can be seen. */
export function NewApiKey({ children }: { children: string }) {
  return (
    <div className="flex flex-col gap-2">
      <p className="text-soft">
        Du siehst ihn nur jetzt. Leg ihn gleich in deinen Passwortmanager.
      </p>
      <Copyable>{children}</Copyable>
    </div>
  );
}

export function Saved({ children = "Gespeichert" }: { children?: ReactNode }) {
  return (
    <span role="status" className="text-accent">
      {children}
    </span>
  );
}
