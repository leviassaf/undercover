import { useCallback, useEffect, useState } from "react";

export function usePoll<T>(
  load: () => Promise<T>,
  intervalMs: number | null,
  keepPolling?: (data: T) => boolean,
): { data: T | undefined; failed: boolean; reload: () => void } {
  const [data, setData] = useState<T>();
  const [failed, setFailed] = useState(false);
  const [round, setRound] = useState(0);
  const reload = useCallback(() => {
    setRound((current) => current + 1);
  }, []);

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setInterval> | undefined;
    const tick = () => {
      load()
        .then((value) => {
          if (!live) return;
          setData(value);
          setFailed(false);
          if (keepPolling && !keepPolling(value)) clearInterval(timer);
        })
        .catch(() => {
          if (live) setFailed(true);
        });
    };
    tick();
    if (intervalMs !== null) timer = setInterval(tick, intervalMs);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [load, intervalMs, keepPolling, round]);

  return { data, failed, reload };
}
