import type { ReactNode } from "react";

function icon(size: number, drawing: ReactNode, width = 1.7) {
  return () => (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={width}
      strokeLinecap="round"
      strokeLinejoin="round"
      className="shrink-0"
    >
      {drawing}
    </svg>
  );
}

export const CustomersIcon = icon(
  20,
  <>
    <circle cx="9" cy="8.5" r="3.3" />
    <path d="M2.8 19.5c.6-3.3 3-5 6.2-5s5.600 1.700 6.200 5M15.500 5.400a3.300 3.300 0 0 1 0 6.200M17.800 14.900c1.900.6 3 2.200 3.400 4.600" />
  </>,
);
export const TemplatesIcon = icon(
  20,
  <>
    <rect x="3.5" y="3.5" width="7" height="9" rx="1.5" />
    <rect x="13.5" y="3.5" width="7" height="5" rx="1.5" />
    <rect x="3.5" y="15.5" width="7" height="5" rx="1.5" />
    <rect x="13.5" y="11.5" width="7" height="9" rx="1.5" />
  </>,
);
export const HelpIcon = icon(
  20,
  <>
    <circle cx="12" cy="12" r="8.7" />
    <path d="M9.6 9.6a2.5 2.5 0 1 1 3.6 2.2c-.8.4-1.2.9-1.2 1.8M12 16.6v.1" />
  </>,
);
export const SettingsIcon = icon(
  20,
  <>
    <circle cx="12" cy="8.2" r="3.7" />
    <path d="M4.8 20c.8-3.7 3.6-5.6 7.2-5.6s6.4 1.9 7.2 5.6" />
  </>,
);
export const OrganisationIcon = icon(
  20,
  <path d="M4 20.5V5.5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v15M14 9.5h4a2 2 0 0 1 2 2v9M2.8 20.5h18.4M7.5 8h3M7.5 12h3M7.5 16h3" />,
);
export const SignOutIcon = icon(
  20,
  <path d="M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4M15 8l4 4-4 4M19 12H9.5" />,
);
export const SearchIcon = icon(
  20,
  <>
    <circle cx="11" cy="11" r="6.500" />
    <path d="m16 16 4.500 4.500" />
  </>,
);
export const MenuIcon = icon(18, <path d="m8 10 4-4 4 4M8 14l4 4 4-4" />, 1.8);
export const DownIcon = icon(18, <path d="m6.5 9.5 5.5 5.5 5.5-5.5" />, 1.8);
export const CopyIcon = icon(
  18,
  <>
    <rect x="8.5" y="8.5" width="12" height="12" rx="2" />
    <path d="M15.5 8.5v-3a2 2 0 0 0-2-2h-8a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h3" />
  </>,
);
export const CopiedIcon = icon(18, <path d="m5 12.5 4.5 4.5L19 7.5" />, 2);
export const AddIcon = icon(18, <path d="M12 5v14M5 12h14" />);
export const BackIcon = icon(18, <path d="M19 12H5.500M11 6l-6 6 6 6" />);
export const IncludedIcon = icon(20, <path d="m5 12.500 4.500 4.500L19 7.500" />, 2);
export const BusyIcon = icon(18, <path d="M12 3.500a8.500 8.500 0 1 1-8.500 8.500" />, 2);
