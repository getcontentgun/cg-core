import type { ReactNode } from "react";

const CELL = "border-b border-line py-3.5 pr-4 text-left align-top font-normal last:pr-0";

export function Table({ children }: { children: ReactNode }) {
  return <table className="w-full border-separate border-spacing-0">{children}</table>;
}

export function Head({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <th
      scope="col"
      className={`border-b border-line-strong pr-4 pb-2.5 text-left text-xs font-medium text-muted last:pr-0 ${className}`}
    >
      {children}
    </th>
  );
}

export function RowHead({ children }: { children: ReactNode }) {
  return (
    <th scope="row" className={CELL}>
      {children}
    </th>
  );
}

export function Cell({ children, className = "" }: { children?: ReactNode; className?: string }) {
  return <td className={`${CELL} ${className}`}>{children}</td>;
}
