import type { Routes } from "./schema";

type Route = keyof Routes;
type Given<R extends Route> = {
  [K in "path" | "body" as Routes[R][K] extends undefined ? never : K]: Routes[R][K];
};
type Arguments<R extends Route> = keyof Given<R> extends never ? [] : [given: Given<R>];

/** Goes to the window when the service does not know the session, or no longer. */
export const SIGNED_OUT = "signed-out";

/** What the service has refused: its sentence, in English, and what explain.ts makes German of. */
export class ApiError extends Error {
  readonly code: string | undefined;
  readonly details: Record<string, unknown>;

  constructor(message: string, code?: string, details: Record<string, unknown> = {}) {
    super(message);
    this.code = code;
    this.details = details;
  }
}

export async function call<R extends Route>(
  route: R,
  ...[given]: Arguments<R>
): Promise<Routes[R]["answer"]> {
  const { path = {}, body } = (given ?? {}) as { path?: Record<string, string>; body?: unknown };
  const [method, pattern = ""] = route.split(" ");
  const address = pattern.replace(/\{(\w+)\}/g, (_, name) => encodeURIComponent(path[name] ?? ""));
  let response: Response;
  try {
    response = await fetch(address, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("The service cannot be reached.", "offline");
  }
  const answer = await response.json().catch(() => ({}));
  if (response.ok) {
    return answer;
  }
  if (response.status === 401) {
    window.dispatchEvent(new Event(SIGNED_OUT));
  }
  const { ok: _, error = `HTTP ${response.status}.`, code, ...details } = answer;
  throw new ApiError(error, code, details);
}
