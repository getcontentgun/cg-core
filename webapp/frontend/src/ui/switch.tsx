import { useId } from "react";
import { Spinner } from "./button";

interface SwitchProps {
  title: string;
  purpose: string;
  /** Something to look out for. */
  warning?: string;
  on: boolean;
  busy?: boolean;
  disabled?: boolean;
  onSwitch: (on: boolean) => void;
}

export function Switch(props: SwitchProps) {
  const { title, purpose, warning, on, busy = false, disabled = false, onSwitch } = props;
  const id = useId();
  const off = busy || disabled;
  return (
    <div className="flex items-center justify-between gap-6 border-b border-line py-2">
      <div>
        <p id={id} className="font-medium">
          {title}
        </p>
        <p id={`${id}-note`} className="text-sm text-muted">
          {purpose} {warning && <span className="text-warning">{warning}</span>}
        </p>
      </div>
      <div className="flex items-center gap-3">
        {busy && (
          <span className="text-accent">
            <Spinner />
          </span>
        )}
        <button
          type="button"
          role="switch"
          aria-checked={on}
          aria-labelledby={id}
          aria-describedby={`${id}-note`}
          aria-disabled={off || undefined}
          onClick={() => off || onSwitch(!on)}
          className="group h-11 w-12 shrink-0 py-2 aria-disabled:cursor-default aria-disabled:opacity-60"
        >
          <span className="block h-7 rounded-full bg-off p-[3px] transition-colors group-aria-checked:bg-accent">
            <span className="block size-5.5 rounded-full bg-white transition-transform group-aria-checked:translate-x-5" />
          </span>
        </button>
      </div>
    </div>
  );
}
