import { Queue } from "./pages/Queue";
import { parseRoute, useHash } from "./router";

export function App() {
  const route = parseRoute(useHash());

  return (
    <>
      <header className="bar">
        <a className="brand" href="#/">
          UnderCover
        </a>
        <span className="tagline">The claims desk</span>
        <nav>
          <a
            href="#/"
            aria-current={route.page === "queue" ? "page" : undefined}
          >
            Queue
          </a>
        </nav>
      </header>
      <main>
        <Queue />
      </main>
    </>
  );
}
