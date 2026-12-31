import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { call } from "../api/client";
import { useActions } from "../api/hooks";
import type { Me } from "../api/schema";
import { initialsOf } from "../lib/names";
import { Spinner } from "../ui/button";
import { MenuIcon, OrganisationIcon, SettingsIcon, SignOutIcon } from "../ui/icons";
import { Problem } from "../ui/layout";
import { isOwner, useSession } from "./session";
import { ITEM } from "./sidebar";

/** Where somebody belongs. */
function placeOf({ tenant }: Me): string {
  if (!tenant) {
    return "Admin";
  }
  return [tenant.company || tenant.name, tenant.plan].filter(Boolean).join(", ");
}

export function UserMenu() {
  const { me, setMe } = useSession();
  const [open, setOpen] = useState(false);
  const { running, run, problemOf } = useActions();
  const navigate = useNavigate();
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
      // The next one to sign in here may not see this page.
      navigate("/");
      setMe(null);
    });

  const name = me.name || me.email;
  const close = () => setOpen(false);
  return (
    <div
      ref={menu}
      className="relative wide:mt-auto wide:border-t wide:border-line-strong/60 wide:pt-2.5"
    >
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-label={`Angemeldet als ${name}`}
        onClick={() => setOpen(!open)}
        className="flex min-h-11 w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left hover:bg-active wide:min-h-14"
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-ink text-xs font-medium text-white uppercase">
          {initialsOf(name)}
        </span>
        <span className="hidden min-w-0 grow leading-snug wide:block">
          <span className="block truncate font-medium">{name}</span>
          <span className="block truncate text-xs text-muted">{placeOf(me)}</span>
        </span>
        <span className="hidden text-muted wide:block">
          <MenuIcon />
        </span>
      </button>
      {open && (
        <div className="absolute top-full right-0 z-10 w-64 rounded-xl border border-line bg-white p-2 shadow-[0_10px_30px_rgb(13_15_1/0.12)] wide:top-auto wide:right-0 wide:bottom-16 wide:left-0 wide:w-auto">
          <p className="px-3 pt-2 pb-2.5 text-xs text-muted wrap-anywhere">{me.email}</p>
          {me.tenant && (
            <div className="mb-1.5 border-b border-line pb-1.5">
              <Link to="/settings/profile" className={ITEM} onClick={close}>
                <SettingsIcon />
                Einstellungen
              </Link>
              {isOwner(me) && (
                <Link to="/settings/team" className={ITEM} onClick={close}>
                  <OrganisationIcon />
                  Organisation
                </Link>
              )}
            </div>
          )}
          <button type="button" className={`${ITEM} w-full`} onClick={signOut}>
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
