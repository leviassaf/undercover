import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { CLAIM_ROUTES, CLAIMS, stubApi } from "./testUtils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("shows the brand, the navigation and the queue", async () => {
  stubApi({ "/api/claims": CLAIMS, "/api/runs/current": null });
  render(<App />);
  expect(screen.getAllByText("UnderCover").length).toBeGreaterThan(0);
  expect(screen.getByRole("link", { name: "Queue" })).toBeDefined();
  expect(screen.getByRole("link", { name: "Instructions" })).toBeDefined();
  expect(await screen.findByText("Maya Patel")).toBeDefined();
});

it("shows a claim for #/claims/<id>", async () => {
  window.location.hash = "#/claims/CLM-1003";
  stubApi(CLAIM_ROUTES);
  render(<App />);
  expect(await screen.findByText("Ana Souza.", { exact: false })).toBeDefined();
});

it("shows the instructions for #/instructions", async () => {
  window.location.hash = "#/instructions";
  stubApi({
    "/api/instructions/queue": "the text",
    "/api/instructions/claim": "claim text",
  });
  render(<App />);
  expect(await screen.findByText("the text")).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Instructions" })
      .getAttribute("aria-current"),
  ).toBe("page");
});
