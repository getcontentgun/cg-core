import { act } from "@testing-library/react";
import { vi } from "vitest";

export const NOW = new Date("2027-01-15T10:00:00Z");

/** For a test that cannot wait. Returns what lets time pass at once; besides that it passes as
 * usual. */
export function startClock() {
  vi.useFakeTimers({
    now: NOW,
    toFake: ["Date", "setTimeout", "clearTimeout"],
    shouldAdvanceTime: true,
    advanceTimeDelta: 5,
  });
  return (milliseconds: number) => act(() => vi.advanceTimersByTime(milliseconds));
}
