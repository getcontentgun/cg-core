import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import { useMatch, useSearchParams } from "react-router";
import { call } from "../api/client";
import { useRemote } from "../api/hooks";
import type { BrandView } from "../api/schema";
import { partsOf, spelledOut } from "../lib/templates";
import { useSession } from "./session";

interface Place {
  hasApi: boolean;
  /** What stands in front of the address of a page, and of a picture. */
  pages: string;
  pictures: string;
  /** Below the heading of a customer that the admin has opened. */
  nested: boolean;
}

interface Brands extends Place {
  /** Each with a title. Undefined until they are loaded. */
  brands: BrandView[] | undefined;
  /** The one in the address, or else the one that was opened last. */
  current: BrandView | undefined;
  error: unknown;
  reload: () => void;
  /** There is nothing but the Default-Bundle yet. */
  waiting: boolean;
}

const BrandsContext = createContext<Brands | null>(null);

/** The brands of a tenant with their templates, for the pages that show some of them. */
export function useBrands(): Brands {
  const brands = useContext(BrandsContext);
  if (!brands) {
    throw new Error("Nobody has loaded the brands.");
  }
  return brands;
}

/** The one part of the templates that the address asks for, if the current brand has it. */
export function useOnlyPart() {
  const { current } = useBrands();
  const [search] = useSearchParams();
  return current && partsOf(current).find(({ id }) => id === search.get("only"));
}

function titled(brands: BrandView[], company: string): BrandView[] {
  const only = brands.length === 1 ? company : "";
  return brands.map((brand) => ({
    ...brand,
    title: brand.title || only || spelledOut(brand.name),
  }));
}

/** The browser keeps the brand that was opened last for the next visit. Before that, and when it is
 * gone, the first one takes its place. */
function useCurrent(brands: BrandView[] | undefined, pages: string): BrandView | undefined {
  const kept = `brand${pages}`;
  const [last, setLast] = useState(() => localStorage.getItem(kept));
  const address = useMatch(`${pages}/templates/:bundle/*`);
  const called = (wanted?: string | null) => brands?.find(({ name }) => name === wanted);
  const opened = called(address?.params.bundle);
  const name = opened?.name;
  useEffect(() => {
    if (name) {
      localStorage.setItem(kept, name);
      setLast(name);
    }
  }, [kept, name]);
  return opened ?? called(last) ?? brands?.[0];
}

interface BrandsProviderProps extends Place {
  load: () => Promise<BrandView[]>;
  company: string;
  hasBundles: boolean;
  children: ReactNode;
}

export function BrandsProvider(props: BrandsProviderProps) {
  const { load, company, hasBundles, children, ...place } = props;
  const { data, error, reload } = useRemote(load);
  const brands = data && titled(data, company);
  const value = {
    ...place,
    brands,
    current: useCurrent(brands, place.pages),
    error,
    reload,
    waiting: !hasBundles && data?.length === 1,
  };
  return <BrandsContext value={value}>{children}</BrandsContext>;
}

/** Those of the own tenant. Somebody who is only an admin has none. */
export function OwnBrands({ children }: { children: ReactNode }) {
  const { tenant } = useSession().me;
  if (!tenant) {
    return children;
  }
  return (
    <BrandsProvider
      load={() => call("GET /api/templates")}
      company={tenant.company}
      hasBundles={tenant.has_bundles}
      hasApi={tenant.has_api}
      pages=""
      pictures="/api"
      nested={false}
    >
      {children}
    </BrandsProvider>
  );
}
