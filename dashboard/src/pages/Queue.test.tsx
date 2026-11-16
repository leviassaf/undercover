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
import { CLAIMS, stubApi } from "../testUtils";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("shows one row per claim with money in dollars and a link to the claim", async () => {
  stubApi({ "/api/claims": CLAIMS });
  render(<Queue />);
  expect(await screen.findByText("Maya Patel")).toBeDefined();
  expect(screen.getAllByRole("row")).toHaveLength(CLAIMS.length + 1);
  expect(screen.getByText("$420.00")).toBeDefined();
  expect(screen.getByText("$1,900.00")).toBeDefined();
  expect(screen.getByText("Trip delay")).toBeDefined();
  expect(screen.getByText("Emergency medical")).toBeDefined();
  const link = screen.getByRole("link", { name: "CLM-1001" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1001");
});

it("shows the decision and the payout of an approval", async () => {
  stubApi({ "/api/claims": CLAIMS });
  render(<Queue />);
  await screen.findByText("Ana Souza");
  expect(screen.getByText("Approved")).toBeDefined();
  expect(screen.getByText("$1,250.00")).toBeDefined();
  expect(screen.getByText("Declined")).toBeDefined();
});

it("counts the claims in each of the four states", async () => {
  stubApi({
    "/api/claims": [...CLAIMS, { ...CLAIMS[0], claim_id: "CLM-1005" }],
  });
  render(<Queue />);
  await screen.findByText("Ana Souza");
  const tiles = screen.getAllByRole("button");
  expect(tiles).toHaveLength(4);
  expect(within(tiles[0]).getByText("2")).toBeDefined();
  expect(within(tiles[0]).getByText("Waiting")).toBeDefined();
  expect(within(tiles[1]).getByText("1")).toBeDefined();
  expect(within(tiles[2]).getByText("Waiting for sign-off")).toBeDefined();
  expect(within(tiles[3]).getByText("Decided")).toBeDefined();
});

it("filters by state when a count is clicked, and clears on a second click", async () => {
  stubApi({ "/api/claims": CLAIMS });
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

it("refreshes by itself", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = stubApi({ "/api/claims": CLAIMS });
  render(<Queue />);
  await screen.findByText("Maya Patel");
  expect(screen.getAllByText("Waiting")).toHaveLength(2);
  fetchMock.mockImplementation(() =>
    Promise.resolve(
      Response.json([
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
