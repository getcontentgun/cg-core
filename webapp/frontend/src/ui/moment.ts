import { useCallback, useEffect, useState } from "react";

/** Says for a moment that something has happened. It begins anew whenever that happens again. */
export function useMoment(milliseconds: number) {
  const [times, setTimes] = useState(0);
  useEffect(() => {
    if (times > 0) {
      const timer = setTimeout(() => setTimes(0), milliseconds);
      return () => clearTimeout(timer);
    }
  }, [times, milliseconds]);
  const set = useCallback(
    (happened: boolean) => setTimes((before) => (happened ? before + 1 : 0)),
    [],
  );
  return [times > 0, set] as const;
}

/** For the word next to a button that saves. */
export const useSaved = () => useMoment(5000);
