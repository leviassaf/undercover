import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Instructions } from "./Instructions";
import { stubApi } from "../testUtils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the instructions and the wording, and nothing to edit", async () => {
  stubApi({
    "/api/instructions": "# Instructions for the UnderCover Agent",
    "/api/policy-wording": "# UnderCover Travel Insurance: Policy Wording",
  });
  render(<Instructions />);
  expect(
    await screen.findByText("# Instructions for the UnderCover Agent"),
  ).toBeDefined();
  expect(
    await screen.findByText("# UnderCover Travel Insurance: Policy Wording"),
  ).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});
