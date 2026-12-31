import { type ReactNode, useEffect, useRef } from "react";
import { Link, NavLink, useLocation } from "react-router";
import { TOPICS, type Topic } from "../lib/help";
import { partsOf } from "../lib/templates";
import { BrandSign } from "../ui/brand-sign";
import { CustomersIcon, HelpIcon, SettingsIcon, TemplatesIcon } from "../ui/icons";
import { useBrands, useOnlyPart } from "./brands";
import { isOwner, useSession } from "./session";

export const ITEM =
  "flex min-h-11 items-center gap-3 rounded-lg px-3 text-left text-ink hover:bg-active hover:text-ink";
const CURRENT = "aria-[current=page]:bg-active aria-[current=page]:font-medium";
const SUB_ITEM =
  "flex min-h-11 items-center gap-3 rounded-lg px-3 whitespace-nowrap text-ink hover:bg-active hover:text-ink wide:min-h-10 wide:whitespace-normal";

interface SidebarProps {
  /** Takes the element that the opened customer puts its pages into. */
  onCustomerPlace: (place: HTMLElement | null) => void;
}

export function Sidebar({ onCustomerPlace }: SidebarProps) {
  const { me } = useSession();
  const { pathname } = useLocation();
  const isAt = (path: string) => pathname === path || pathname.startsWith(`${path}/`);
  return (
    <nav
      aria-label="Hauptmenü"
      className="order-last flex w-full flex-wrap gap-0.5 wide:order-none wide:-mx-1.5 wide:-my-1 wide:w-auto wide:min-h-0 wide:grow wide:flex-col wide:flex-nowrap wide:overflow-y-auto wide:px-1.5 wide:py-1"
    >
      {me.is_admin && (
        <>
          <Item
            to="/customers"
            icon={<CustomersIcon />}
            current={pathname === "/customers" || isAt("/new-customer")}
          >
            Kunden
          </Item>
          <div ref={onCustomerPlace} className="contents" />
        </>
      )}
      {me.tenant && (
        <>
          <TemplateItems open={isAt("/templates")} />
          <Item to="/help" icon={<HelpIcon />} current={isAt("/help")}>
            Hilfe
          </Item>
          {isAt("/help") && <HelpItems />}
          {isAt("/settings") && (
            <>
              <Item to="/settings/profile" icon={<SettingsIcon />}>
                Einstellungen
              </Item>
              <SubMenu label="Einstellungen">
                <SubItem to="/settings/profile">Profil</SubItem>
                {isOwner(me) && (
                  <>
                    <SubItem to="/settings/team">Team</SubItem>
                    <SubItem to="/settings/plan">Plan</SubItem>
                    <SubItem to="/settings/billing">Rechnungsadresse</SubItem>
                  </>
                )}
              </SubMenu>
            </>
          )}
          <BrandItems atTemplates={isAt("/templates")} />
        </>
      )}
    </nav>
  );
}

interface ItemProps {
  to: string;
  icon: ReactNode;
  current?: boolean;
  children: ReactNode;
}

function Item({ to, icon, current, children }: ItemProps) {
  return (
    <Link to={to} aria-current={current ? "page" : undefined} className={`${ITEM} ${CURRENT}`}>
      <span className="hidden sm:block">{icon}</span>
      {children}
    </Link>
  );
}

interface SubMenuProps {
  label: string;
  /** Where the label stands above the items: over their words, or at the edge of the menu. Without
   * it the item above says the same. */
  labelled?: "inside" | "outside";
  className?: string;
  children: ReactNode;
}

/** The pages below an item: under it, or on a phone in a row of their own. */
export function SubMenu({ label, labelled, className = "", children }: SubMenuProps) {
  const { pathname } = useLocation();
  const row = useRef<HTMLUListElement>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: Another page has another current item.
  useEffect(() => {
    const current = row.current?.querySelector<HTMLElement>("[aria-current]");
    if (row.current && current) {
      const free = row.current.clientWidth - current.offsetWidth;
      row.current.scrollLeft = current.offsetLeft - free / 2;
    }
  }, [pathname]);
  return (
    <div className={`order-last w-full wide:order-none ${className}`}>
      {labelled && (
        <p
          className={`hidden truncate pt-1.5 pr-3 pb-1 text-xs text-muted wide:block ${
            labelled === "inside" ? "pl-11" : "pl-3"
          }`}
        >
          {label}
        </p>
      )}
      <ul
        ref={row}
        aria-label={label}
        className="relative -mx-3.5 flex gap-0.5 overflow-x-auto px-3.5 [scrollbar-width:none] wide:mx-0 wide:flex-col wide:overflow-visible wide:px-0"
      >
        {children}
      </ul>
    </div>
  );
}

/** In line with the words of the item above. */
export function SubItem({ to, children }: { to: string; children: ReactNode }) {
  return (
    <li>
      <NavLink to={to} className={`${SUB_ITEM} ${CURRENT} wide:pl-11`}>
        {children}
      </NavLink>
    </li>
  );
}

interface PartItemProps {
  to: string;
  current?: boolean;
  children: ReactNode;
}

/** The same for a part of a page, which has no path of its own. */
function PartItem({ to, current, children }: PartItemProps) {
  return (
    <li>
      <Link
        to={to}
        aria-current={current ? "page" : undefined}
        className={`${SUB_ITEM} ${CURRENT} wide:pl-11`}
      >
        {children}
      </Link>
    </li>
  );
}

/** All templates of the current brand, and below them each part alone. */
function TemplateItems({ open }: { open: boolean }) {
  const { current } = useBrands();
  const only = useOnlyPart();
  return (
    <>
      <Item to="/templates" icon={<TemplatesIcon />} current={open && !only}>
        Templates
      </Item>
      {open && current && (
        <SubMenu label="Templates">
          {partsOf(current).map(({ id, title }) => (
            <PartItem key={id} to={`/templates?only=${id}`} current={id === only?.id}>
              {title}
            </PartItem>
          ))}
        </SubMenu>
      )}
    </>
  );
}

/** They all are on one page, so none of them is the current one. */
function HelpItems() {
  const { brands, hasApi } = useBrands();
  const there: Record<Topic, boolean> = {
    setup: true,
    chat: true,
    carousel: brands?.some(({ carousel }) => carousel) ?? false,
    api: hasApi,
  };
  return (
    <SubMenu label="Hilfe">
      {(Object.keys(TOPICS) as Topic[])
        .filter((topic) => there[topic])
        .map((topic) => (
          <PartItem key={topic} to={`/help#${topic}`}>
            {TOPICS[topic]}
          </PartItem>
        ))}
    </SubMenu>
  );
}

/** Only for a customer with several of them. On a phone they belong to the templates. Another brand
 * shows the same part of its templates. */
function BrandItems({ atTemplates }: { atTemplates: boolean }) {
  const { brands = [], current } = useBrands();
  const { search } = useLocation();
  if (brands.length < 2) {
    return null;
  }
  const mark = atTemplates ? "page" : "true";
  return (
    <SubMenu
      label="Marken"
      labelled="outside"
      className={`wide:mt-4 wide:block ${atTemplates ? "" : "hidden"}`}
    >
      {brands.map(({ name, title, colors }) => (
        <li key={name}>
          <Link
            to={`/templates/${name}${search}`}
            aria-current={name === current?.name ? mark : undefined}
            className={`${SUB_ITEM} aria-[current]:font-medium`}
          >
            <BrandSign colors={colors} />
            {title}
          </Link>
        </li>
      ))}
    </SubMenu>
  );
}
