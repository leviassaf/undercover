import { Claim } from "./pages/Claim";
import { Instructions } from "./pages/Instructions";
import { Queue } from "./pages/Queue";
import { parseRoute, useHash } from "./router";

export function App() {
  const route = parseRoute(useHash());
  const current = (page: string) => (route.page === page ? "page" : undefined);

  return (
    <>
      <header className="bar">
        <a className="brand" href="#/">
          UnderCover
        </a>
        <span className="tagline">The claims desk</span>
        <nav>
          <a href="#/" aria-current={current("queue")}>
            Queue
          </a>
          <a href="#/instructions" aria-current={current("instructions")}>
            Instructions
          </a>
        </nav>
      </header>
      <main>
        {route.page === "claim" ? <Claim id={route.id} /> : null}
        {route.page === "instructions" ? <Instructions /> : null}
        {route.page === "queue" ? <Queue /> : null}
      </main>
    </>
  );
}
