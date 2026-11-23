import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Queue } from "./Queue";
import { CLAIMS, RUN, stubApi } from "../testUtils";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const ROUTES = { "/api/claims": CLAIMS, "/api/runs/current": null };

it("shows one row per claim with money in dollars and a link to the claim", async () => {
  stubApi(ROUTES);
  render(<Queue />);
  expect(await screen.findByText("Maya Patel")).toBeDefined();
  expect(screen.getAllByRole("row")).toHaveLength(CLAIMS.length + 1);
  expect(screen.getByText("$420.00")).toBeDefined();
  expect(screen.getByText("$1,900.00")).toBeDefined();
  expect(screen.getByText("Trip delay")).toBeDefined();
  expect(screen.getAllByText("Emergency medical").length).toBeGreaterThan(0);
  const link = screen.getByRole("link", { name: "CLM-1001" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1001");
});

it("shows the decision and the payout of an approval", async () => {
  stubApi(ROUTES);
  render(<Queue />);
  await screen.findByText("Ana Souza");
  expect(screen.getByText("Approved")).toBeDefined();
  expect(screen.getByText("$1,250.00")).toBeDefined();
  expect(screen.getByText("Declined")).toBeDefined();
});

it("counts the claims in each of the five states", async () => {
  stubApi({
    ...ROUTES,
    "/api/claims": [...CLAIMS, { ...CLAIMS[0], claim_id: "CLM-1005" }],
  });
  render(<Queue />);
  await screen.findByText("Ana Souza");
  const tiles = screen.getAllByRole("button");
  expect(tiles).toHaveLength(5);
  expect(within(tiles[0]).getByText("2")).toBeDefined();
  expect(within(tiles[0]).getByText("Waiting")).toBeDefined();
  expect(within(tiles[1]).getByText("1")).toBeDefined();
  expect(within(tiles[2]).getByText("Waiting for sign-off")).toBeDefined();
  expect(within(tiles[3]).getByText("Decided")).toBeDefined();
  expect(within(tiles[4]).getByText("1")).toBeDefined();
  expect(within(tiles[4]).getByText("Left for a handler")).toBeDefined();
});

it("filters by state when a count is clicked, and clears on a second click", async () => {
  stubApi(ROUTES);
  render(<Queue />);
  await screen.findByText("Ana Souza");
  const waiting = screen.getAllByRole("button")[0];
  fireEvent.click(waiting);
  expect(screen.getAllByRole("row")).toHaveLength(2);
  expect(screen.queryByText("Ana Souza")).toBeNull();
  expect(waiting.getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(waiting);
  expect(screen.getAllByRole("row")).toHaveLength(CLAIMS.length + 1);
});

it("filters by the fifth state", async () => {
  stubApi(ROUTES);
  render(<Queue />);
  await screen.findByText("Ana Souza");
  fireEvent.click(screen.getAllByRole("button")[4]);
  expect(screen.getAllByRole("row")).toHaveLength(2);
  expect(screen.getByText("Lena Fischer")).toBeDefined();
  expect(screen.queryByText("Maya Patel")).toBeNull();
});

it("refreshes by itself", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = stubApi(ROUTES);
  render(<Queue />);
  await screen.findByText("Maya Patel");
  expect(screen.getAllByText("Waiting")).toHaveLength(2);
  fetchMock.mockImplementation((path) =>
    Promise.resolve(
      path === "/api/runs/current"
        ? Response.json(null)
        : Response.json([
            { ...CLAIMS[0], status: "in_progress" },
            ...CLAIMS.slice(1),
          ]),
    ),
  );
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(screen.getAllByText("In progress")).toHaveLength(3);
});

it("says so when the queue cannot be loaded", async () => {
  stubApi({});
  render(<Queue />);
  expect(
    await screen.findByText("The queue could not be loaded."),
  ).toBeDefined();
});

it("shows the current run with its cap and each to-do item", async () => {
  stubApi({ ...ROUTES, "/api/runs/current": RUN });
  render(<Queue />);
  const panel = await screen.findByLabelText("Current run");
  expect(within(panel).getByText("Working")).toBeDefined();
  expect(within(panel).getByText("3")).toBeDefined();
  expect(within(panel).getByText("CLM-1001 trip delay")).toBeDefined();
  expect(within(panel).getByText("Done")).toBeDefined();
  expect(within(panel).getByText("In progress")).toBeDefined();
  expect(within(panel).getByText("To do")).toBeDefined();
  expect(within(panel).getByText("Left for a handler")).toBeDefined();
  expect(within(panel).getAllByRole("listitem")).toHaveLength(4);
  expect(within(panel).queryByText("Summary")).toBeNull();
});

it("shows the summary only when the run is finished", async () => {
  const finished = { ...RUN, status: "finished", summary: "Four claims." };
  stubApi({ ...ROUTES, "/api/runs/current": finished });
  render(<Queue />);
  const panel = await screen.findByLabelText("Current run");
  expect(await within(panel).findByText("Four claims.")).toBeDefined();
  expect(within(panel).getByText("Finished")).toBeDefined();
  expect(within(panel).getByText("Summary")).toBeDefined();
});

it("shows the reason for a failed run as a problem", async () => {
  const failed = { ...RUN, status: "failed", summary: "The quota ran out." };
  stubApi({ ...ROUTES, "/api/runs/current": failed });
  render(<Queue />);
  const panel = await screen.findByLabelText("Current run");
  expect(await within(panel).findByText("The quota ran out.")).toBeDefined();
  expect(within(panel).getByText("Failed")).toBeDefined();
  expect(within(panel).getByText("Problem")).toBeDefined();
  expect(within(panel).queryByText("Summary")).toBeNull();
});

it("does not show a summary for a stopped run", async () => {
  const stopped = { ...RUN, status: "stopped", summary: "Old text." };
  stubApi({ ...ROUTES, "/api/runs/current": stopped });
  render(<Queue />);
  expect(await screen.findByText("Stopped")).toBeDefined();
  expect(screen.queryByText("Old text.")).toBeNull();
});

it("says the list is not written yet, for a run with no to-do items", async () => {
  stubApi({ ...ROUTES, "/api/runs/current": { ...RUN, todos: [], cap: 1 } });
  render(<Queue />);
  expect(
    await screen.findByText("The agent has not written its to-do list yet."),
  ).toBeDefined();
  expect(screen.getByText("claim.", { exact: false })).toBeDefined();
});

it("has no run panel before the first run", async () => {
  stubApi(ROUTES);
  render(<Queue />);
  await screen.findByText("Maya Patel");
  expect(screen.queryByLabelText("Current run")).toBeNull();
});

it("refreshes the run panel by itself", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const routes: Record<string, unknown> = {
    ...ROUTES,
    "/api/runs/current": RUN,
  };
  stubApi(routes);
  render(<Queue />);
  await screen.findByText("CLM-1003 medical");
  expect(screen.getAllByText("To do")).toHaveLength(1);
  routes["/api/runs/current"] = {
    ...RUN,
    todos: RUN.todos.map((todo) => ({ ...todo, status: "done" })),
  };
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(screen.queryByText("To do")).toBeNull();
  expect(screen.getAllByText("Done")).toHaveLength(4);
});
