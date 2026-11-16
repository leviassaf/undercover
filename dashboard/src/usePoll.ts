import { useEffect, useState } from "react";

export function usePoll<T>(
  load: () => Promise<T>,
  intervalMs: number | null,
): { data: T | undefined; failed: boolean } {
  const [data, setData] = useState<T>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    const tick = () => {
      load()
        .then((value) => {
          if (!live) return;
          setData(value);
          setFailed(false);
        })
        .catch(() => {
          if (live) setFailed(true);
        });
    };
    tick();
    if (intervalMs === null) {
      return () => {
        live = false;
      };
    }
    const timer = setInterval(tick, intervalMs);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [load, intervalMs]);

  return { data, failed };
}
