import { createContext, type ReactNode, useContext } from "react";
import { call } from "../api/client";
import { useRemote } from "../api/hooks";
import type { BrandView } from "../api/schema";
import { spelledOut } from "../lib/templates";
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

function titled(brands: BrandView[], company: string): BrandView[] {
  const only = brands.length === 1 ? company : "";
  return brands.map((brand) => ({
    ...brand,
    title: brand.title || only || spelledOut(brand.name),
  }));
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
  const value = {
    ...place,
    brands: data && titled(data, company),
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
