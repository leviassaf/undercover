import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Claim } from "./Claim";
import {
  CLAIM_ROUTES,
  DECIDED,
  DETAIL,
  STEPS,
  stubApi,
  WAITING,
} from "../testUtils";
import type { ClaimDetail, Step } from "../api";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("shows the claim in full", async () => {
  stubApi(CLAIM_ROUTES);
  render(<Claim id="CLM-1003" />);
  expect(await screen.findByText(DETAIL.story)).toBeDefined();
  expect(screen.getByText("Hospital visit")).toBeDefined();
  expect(screen.getByText("$2,400.00", { selector: "strong" })).toBeDefined();
  expect(screen.getByText("Hospital bill")).toBeDefined();
  expect(screen.getByText("Waiting for sign-off")).toBeDefined();
  expect(screen.getByRole("link", { name: "Back to the queue" })).toBeDefined();
});

it("shows the decision, its reasons and the policy section", async () => {
  stubApi(CLAIM_ROUTES);
  render(<Claim id="CLM-1003" />);
  expect(
    await screen.findByText("The injury is covered and the bill is itemized."),
  ).toBeDefined();
  expect(screen.getByText("Approved")).toBeDefined();
  expect(screen.getAllByText("$1,250.00").length).toBeGreaterThan(0);
  expect(screen.getByText(/Section 7, Emergency Medical/)).toBeDefined();
});

it("shows the policy, the history and the agent's steps", async () => {
  stubApi(CLAIM_ROUTES);
  render(<Claim id="CLM-1003" />);
  expect(await screen.findByText("POL-2003")).toBeDefined();
  expect(screen.getByText(/Lisbon, Portugal, 2026-06-22/)).toBeDefined();
  expect(await screen.findByText("CLM-0300")).toBeDefined();
  expect(screen.getByText(STEPS[0].text)).toBeDefined();
  expect(screen.getByText(STEPS[1].text)).toBeDefined();
  expect(screen.getByText("Tool call")).toBeDefined();
  expect(screen.getByText("Result")).toBeDefined();
});

it("offers the sign-off for a claim waiting for it, and posts it", async () => {
  const routes: Record<string, unknown> = {
    ...CLAIM_ROUTES,
    "/api/claims/CLM-1003/sign-off": {},
  };
  const fetchMock = stubApi(routes);
  render(<Claim id="CLM-1003" />);
  const button = await screen.findByRole("button", {
    name: /Sign off and pay/,
  });
  expect(button.textContent).toBe("Sign off and pay $1,250.00");
  expect((button as HTMLButtonElement).disabled).toBe(true);
  expect(screen.getByText(/on hold until a handler signs off/)).toBeDefined();

  const select = await screen.findByRole("combobox");
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(select, { target: { value: "HND-01" } });
  routes["/api/claims/CLM-1003"] = DECIDED;
  fireEvent.click(button);

  expect(await screen.findByText(/Signed off by Dana Whitfield/)).toBeDefined();
  expect(screen.getByText(/Paid/)).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
  const post = fetchMock.mock.calls.find(([path]) =>
    path.endsWith("/sign-off"),
  );
  expect(post?.[1]?.body).toBe(JSON.stringify({ handler_id: "HND-01" }));
});

it("says so when the sign-off fails", async () => {
  stubApi(CLAIM_ROUTES);
  render(<Claim id="CLM-1003" />);
  const select = await screen.findByRole("combobox");
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(select, { target: { value: "HND-01" } });
  fireEvent.click(screen.getByRole("button"));
  expect(
    await screen.findByText("The sign-off did not go through."),
  ).toBeDefined();
});

it("has no sign-off for a decided claim", async () => {
  stubApi({ ...CLAIM_ROUTES, "/api/claims/CLM-1003": DECIDED });
  render(<Claim id="CLM-1003" />);
  expect(await screen.findByText(/Signed off by Dana Whitfield/)).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.queryByRole("combobox")).toBeNull();
});

it("lists the sections the agent read, in order", async () => {
  stubApi(CLAIM_ROUTES);
  render(<Claim id="CLM-1003" />);
  const items = await screen.findAllByText(/, section /);
  expect(items).toHaveLength(2);
  expect(items[0].textContent).toContain(
    "Policy wording, section 3, Trip Delay",
  );
  expect(items[1].textContent).toContain(
    "Claims manual, section 10, Meals without receipts",
  );
  expect(screen.getByText("What the agent read")).toBeDefined();
});

it("says so when the agent has read nothing", async () => {
  stubApi({ ...CLAIM_ROUTES, "/api/claims/CLM-1003/reads": [] });
  render(<Claim id="CLM-1003" />);
  expect(
    await screen.findByText("The agent has not read any sections."),
  ).toBeDefined();
});

it("labels a failed step as a problem", async () => {
  const error: Step = {
    id: 3,
    thread_id: "t1",
    kind: "error",
    text: "TimeoutError: The model timed out.",
    at: "2026-11-16T18:00:00+00:00",
  };
  stubApi({ ...CLAIM_ROUTES, "/api/claims/CLM-1003/steps": [...STEPS, error] });
  render(<Claim id="CLM-1003" />);
  expect(await screen.findByText("Problem")).toBeDefined();
  expect(screen.getByText(error.text)).toBeDefined();
});

it("shows a note and no sign-off for a claim left for a handler", async () => {
  const left: ClaimDetail = {
    ...DETAIL,
    status: "left_for_handler",
    decision: null,
  };
  stubApi({ ...CLAIM_ROUTES, "/api/claims/CLM-1003": left });
  render(<Claim id="CLM-1003" />);
  expect(await screen.findByText(/A handler needs to decide it/)).toBeDefined();
  expect(screen.getAllByText("Left for a handler").length).toBeGreaterThan(1);
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.queryByText(/on hold until a handler signs off/)).toBeNull();
  expect(screen.queryByText("Decision")).toBeNull();
});

it("has no decision panel before a decision, and says the agent has not started", async () => {
  stubApi({
    ...CLAIM_ROUTES,
    "/api/claims/CLM-1003": WAITING,
    "/api/claims/CLM-1003/steps": [],
  });
  render(<Claim id="CLM-1003" />);
  expect(
    await screen.findByText("The agent has not started on this claim."),
  ).toBeDefined();
  expect(screen.queryByText("Decision")).toBeNull();
});

it("keeps refreshing while the agent works, then stops", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const routes: Record<string, unknown> = {
    ...CLAIM_ROUTES,
    "/api/claims/CLM-1003": WAITING,
    "/api/claims/CLM-1003/steps": [],
    "/api/claims/CLM-1003/reads": [],
  };
  const fetchMock = stubApi(routes);
  render(<Claim id="CLM-1003" />);
  await screen.findByText("The agent has not started on this claim.");

  routes["/api/claims/CLM-1003/steps"] = STEPS;
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(await screen.findByText(STEPS[0].text)).toBeDefined();

  routes["/api/claims/CLM-1003"] = DETAIL;
  await act(() => vi.advanceTimersByTimeAsync(2000));
  await waitFor(() => {
    expect(screen.getByText(/on hold until a handler signs off/)).toBeDefined();
  });
  const calls = fetchMock.mock.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(6000));
  expect(fetchMock.mock.calls).toHaveLength(calls);
});

it("says so when the claim cannot be loaded", async () => {
  stubApi({});
  render(<Claim id="CLM-9999" />);
  expect(
    await screen.findByText("This claim could not be loaded."),
  ).toBeDefined();
});
