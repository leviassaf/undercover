import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Instructions } from "./Instructions";
import { stubApi } from "../testUtils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the queue and claim instructions, and nothing to edit", async () => {
  stubApi({
    "/api/instructions/queue": "# Instructions for the UnderCover Queue Agent",
    "/api/instructions/claim": "# Instructions for the UnderCover Agent",
  });
  render(<Instructions />);
  expect(
    await screen.findByText("# Instructions for the UnderCover Queue Agent"),
  ).toBeDefined();
  expect(
    await screen.findByText("# Instructions for the UnderCover Agent"),
  ).toBeDefined();
  expect(screen.getByRole("heading", { name: "Queue agent" })).toBeDefined();
  expect(screen.getByRole("heading", { name: "Claim agent" })).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});
