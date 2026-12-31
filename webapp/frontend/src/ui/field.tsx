import { type ComponentProps, type ReactNode, useEffect, useId, useRef } from "react";
import { DownIcon } from "./icons";

const CONTROL =
  "min-h-11 w-full rounded-lg border border-control bg-white px-3 aria-invalid:border-danger";

interface FieldProps extends Omit<ComponentProps<"input">, "id" | "ref"> {
  label: string;
  hint?: ReactNode;
  /** What is wrong with the value. The field takes the focus, it may be out of sight. */
  error?: string;
}

export function Field({ label, hint, error, className = "", ...input }: FieldProps) {
  const id = useId();
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (error) {
      ref.current?.focus();
    }
  }, [error]);
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <input
        {...input}
        ref={ref}
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={hint || error ? `${id}-note` : undefined}
        className={`${CONTROL} read-only:border-line-strong read-only:bg-sidebar read-only:text-soft`}
      />
      {(hint || error) && (
        <div id={`${id}-note`} className="flex flex-col gap-1 text-xs text-muted">
          {error && <p className="text-danger">{error}</p>}
          {hint && <p>{hint}</p>}
        </div>
      )}
    </div>
  );
}

interface SelectProps extends Omit<ComponentProps<"select">, "id"> {
  label: string;
}

/** With an arrow of its own, because every browser puts another one somewhere else. */
export function Select({ label, className = "", children, ...select }: SelectProps) {
  const id = useId();
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <div className="relative">
        <select {...select} id={id} className={`${CONTROL} appearance-none pr-10`}>
          {children}
        </select>
        <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-muted">
          <DownIcon />
        </span>
      </div>
    </div>
  );
}

export function FieldGrid({ children }: { children: ReactNode }) {
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(min(260px,100%),1fr))] gap-x-4 gap-y-5">
      {children}
    </div>
  );
}
