import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { CLAIMS, stubApi } from "./testUtils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the brand, the navigation and the queue", async () => {
  stubApi({ "/api/claims": CLAIMS });
  render(<App />);
  expect(screen.getAllByText("UnderCover").length).toBeGreaterThan(0);
  expect(screen.getByRole("link", { name: "Queue" })).toBeDefined();
  expect(await screen.findByText("Maya Patel")).toBeDefined();
});
