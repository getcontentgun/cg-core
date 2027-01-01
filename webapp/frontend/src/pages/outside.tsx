import type { ReactNode } from "react";
import logo from "../logo.svg";

/** The frame of a page for somebody who has not signed in. */
export function Outside({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-6 bg-sidebar px-4 py-8">
      <main className="flex w-full max-w-105 flex-col gap-6 rounded-xl border border-line bg-white px-6 py-8 sm:px-9">
        <img src={logo} alt="ContentGun" width="164" height="19" />
        {children}
      </main>
      <footer className="flex gap-6 text-xs">
        <a href="https://contentgun.de/impressum/" className="text-muted">
          Impressum
        </a>
        <a href="https://contentgun.de/datenschutz/" className="text-muted">
          Datenschutz
        </a>
      </footer>
    </div>
  );
}
