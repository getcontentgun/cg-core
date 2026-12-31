import { useEffect, useRef, useState } from "react";
import { Link, Outlet, useLocation } from "react-router";
import { call } from "../api/client";
import { useActions } from "../api/hooks";
import logo from "../logo.svg";
import { Spinner } from "../ui/button";
import { CustomersIcon, MenuIcon, SignOutIcon } from "../ui/icons";
import { Problem } from "../ui/layout";

const ITEM = "flex min-h-11 w-full items-center gap-3 rounded-lg px-3 text-left hover:bg-active";

interface FrameProps {
  email: string;
  onSignedOut: () => void;
}

export function Frame({ email, onSignedOut }: FrameProps) {
  const { pathname } = useLocation();
  const atCustomers = /^\/(customers|new-customer)(\/|$)/.test(pathname);
  return (
    <div className="flex min-h-dvh flex-col wide:flex-row">
      <aside className="bg-sidebar wide:w-71 wide:shrink-0">
        <div className="flex flex-wrap items-center justify-between gap-y-2 px-3.5 pt-3 pb-2 wide:sticky wide:top-0 wide:h-dvh wide:flex-col wide:flex-nowrap wide:items-stretch wide:justify-start wide:gap-7 wide:pt-6.5 wide:pb-3.5">
          <Link to="/customers" className="ml-2.5 self-center wide:self-start">
            <img src={logo} alt="ContentGun" width="164" height="19" />
          </Link>
          <nav aria-label="Hauptmenü" className="order-last w-full wide:order-none">
            <Link
              to="/customers"
              aria-current={atCustomers ? "page" : undefined}
              className={`${ITEM} text-ink aria-[current=page]:bg-active aria-[current=page]:font-medium`}
            >
              <CustomersIcon />
              Kunden
            </Link>
          </nav>
          <UserMenu email={email} onSignedOut={onSignedOut} />
        </div>
      </aside>
      <main className="min-w-0 grow px-[clamp(20px,4vw,56px)] pt-8 pb-16 wide:pt-11">
        <div className="mx-auto flex max-w-280 flex-col gap-8 wide:gap-10">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

function UserMenu({ email, onSignedOut }: FrameProps) {
  const [open, setOpen] = useState(false);
  const { running, run, problemOf } = useActions();
  const menu = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onPointer = (event: PointerEvent) => {
      if (!menu.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const signOut = () =>
    run("sign-out", async () => {
      await call("POST /api/logout");
      onSignedOut();
    });

  return (
    <div
      ref={menu}
      className="relative wide:mt-auto wide:border-t wide:border-line-strong/60 wide:pt-2.5"
    >
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-label={`Angemeldet als ${email}`}
        onClick={() => setOpen(!open)}
        className="flex min-h-11 w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left hover:bg-active wide:min-h-14"
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-ink text-xs font-medium text-white uppercase">
          {email.slice(0, 2)}
        </span>
        <span className="hidden min-w-0 grow leading-snug wide:block">
          <span className="block truncate font-medium">{email}</span>
          <span className="block text-xs text-muted">Admin</span>
        </span>
        <span className="hidden text-muted wide:block">
          <MenuIcon />
        </span>
      </button>
      {open && (
        <div className="absolute top-full right-0 z-10 w-64 rounded-xl border border-line bg-white p-2 shadow-[0_10px_30px_rgb(13_15_1/0.12)] wide:top-auto wide:right-0 wide:bottom-16 wide:left-0 wide:w-auto">
          <p className="px-3 pt-2 pb-2.5 text-xs text-muted wrap-anywhere">{email}</p>
          <button type="button" className={ITEM} onClick={signOut}>
            {running ? <Spinner /> : <SignOutIcon />}
            Abmelden
          </button>
          <div className="px-3">
            <Problem error={problemOf("sign-out")} />
          </div>
        </div>
      )}
    </div>
  );
}
