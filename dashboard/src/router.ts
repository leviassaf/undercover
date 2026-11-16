import { useSyncExternalStore } from "react";

export type Route =
  { page: "queue" } | { page: "claim"; id: string } | { page: "instructions" };

export function parseRoute(hash: string): Route {
  const [, first, second] = hash.split("/");
  if (first === "claims" && second) return { page: "claim", id: second };
  if (first === "instructions") return { page: "instructions" };
  return { page: "queue" };
}

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

export function useHash(): string {
  return useSyncExternalStore(subscribe, () => window.location.hash);
}
