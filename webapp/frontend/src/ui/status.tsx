import type { TenantView } from "../api/schema";

type State = TenantView["status"];

export const STATES: Record<State, string> = {
  active: "Aktiv",
  "no bundle": "Bundle fehlt",
  locked: "Gesperrt",
};
const DOTS: Record<State, string> = {
  active: "border-accent bg-accent",
  "no bundle": "border-warning",
  locked: "border-danger",
};

export function Status({ children }: { children: State }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span aria-hidden="true" className={`size-2.5 rounded-full border-2 ${DOTS[children]}`} />
      {STATES[children]}
    </span>
  );
}
