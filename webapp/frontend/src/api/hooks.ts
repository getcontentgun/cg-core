import { useCallback, useEffect, useRef, useState } from "react";

/** Loads something once, and again when asked to. */
export function useRemote<T>(load: () => Promise<T>) {
  const [state, setState] = useState<{ data?: T; error?: unknown }>({});
  const first = useRef(load);
  const reload = useCallback(() => {
    setState({});
    first.current().then(
      (data) => setState({ data }),
      (error) => setState({ error }),
    );
  }, []);
  useEffect(reload, [reload]);
  return { ...state, reload };
}

/** Runs one action at a time, because a change that the other services load takes seconds. Each
 * has a name, so that what it belongs to can show how it is going and why it has failed. */
export function useActions() {
  const [running, setRunning] = useState<string>();
  const [failed, setFailed] = useState<{ name: string; error: unknown }>();
  const busy = useRef(false);

  async function run(name: string, action: () => Promise<void>): Promise<boolean> {
    if (busy.current) {
      return false;
    }
    busy.current = true;
    setRunning(name);
    setFailed(undefined);
    try {
      await action();
      return true;
    } catch (error) {
      setFailed({ name, error });
      return false;
    } finally {
      busy.current = false;
      setRunning(undefined);
    }
  }

  return {
    running,
    run,
    problemOf: (name: string) => (failed?.name === name ? failed.error : undefined),
    forget: () => setFailed(undefined),
  };
}
