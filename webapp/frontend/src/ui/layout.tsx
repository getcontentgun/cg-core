import { type ReactNode, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router";
import { explain } from "../api/explain";
import { Button } from "./button";
import { Copyable } from "./copy";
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

/** For the heading of a page. It takes the focus after a click on a link, because the link is gone,
 * but not on the first page of a visit. */
export function useArrival<E extends HTMLElement>(wanted = true) {
  const { key } = useLocation();
  const [arrived] = useState(key !== "default" && wanted);
  const ref = useRef<E>(null);
  useEffect(() => {
    if (arrived) {
      ref.current?.focus();
    }
  }, [arrived]);
  return ref;
}

/** Goes to the part of the page that the address names, as soon as it is there, and also when a link
 * names it again. */
export function usePartOfPage(there = true) {
  const location = useLocation();
  useEffect(() => {
    if (there) {
      const part = document.getElementById(location.hash.slice(1));
      part?.scrollIntoView();
      part?.focus({ preventScroll: true });
    }
  }, [location, there]);
}

interface PageTitleProps {
  children: string;
  /** For a page with a field to begin with. */
  leaveFocus?: boolean;
}

/** The heading of a page, also in the tab of the browser. */
export function PageTitle({ children, leaveFocus = false }: PageTitleProps) {
  const ref = useArrival<HTMLHeadingElement>(!leaveFocus);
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

interface SectionProps {
  /** For an address that leads right here. */
  id?: string;
  title: string;
  children: ReactNode;
}

export function Section({ id, title, children }: SectionProps) {
  return (
    <section id={id} tabIndex={id ? -1 : undefined} className="flex scroll-mt-8 flex-col gap-4.5">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

/** One line of a list that says what something has. */
export function Row({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap justify-between gap-x-6 gap-y-1 border-b border-line py-3">
      <dt>{title}</dt>
      <dd className="text-soft">{children}</dd>
    </div>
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

export function Saved({ shown }: { shown: boolean }) {
  return (
    <span role="status" className="text-accent">
      {shown && "Gespeichert"}
    </span>
  );
}
