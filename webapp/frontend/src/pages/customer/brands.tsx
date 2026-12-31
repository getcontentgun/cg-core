import { Outlet } from "react-router";
import { call } from "../../api/client";
import { BrandsProvider } from "../brands";
import { useCustomer } from "./customer";

/** For the pages that show the admin what a customer sees. */
export function CustomerBrands() {
  const context = useCustomer();
  const { name, company, bundles, modules } = context.tenant;
  return (
    <BrandsProvider
      load={() => call("GET /api/tenants/{name}/templates", { path: { name } })}
      company={company}
      hasBundles={bundles.length > 0}
      hasApi={modules.includes("api")}
      pages={`/customers/${name}`}
      pictures={`/api/tenants/${name}`}
      nested
    >
      <Outlet context={context} />
    </BrandsProvider>
  );
}
