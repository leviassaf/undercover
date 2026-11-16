import { describe, expect, it } from "vitest";
import { claimType, money } from "./format";
import { parseRoute } from "./router";

describe("format", () => {
  it("writes money in US dollars", () => {
    expect(money(1250)).toBe("$1,250.00");
    expect(money(0)).toBe("$0.00");
  });

  it("makes a claim type readable", () => {
    expect(claimType("trip_delay")).toBe("Trip delay");
  });
});

describe("parseRoute", () => {
  it("finds the page in the hash", () => {
    expect(parseRoute("")).toEqual({ page: "queue" });
    expect(parseRoute("#/")).toEqual({ page: "queue" });
    expect(parseRoute("#/claims/CLM-1001")).toEqual({
      page: "claim",
      id: "CLM-1001",
    });
    expect(parseRoute("#/instructions")).toEqual({ page: "instructions" });
    expect(parseRoute("#/nowhere")).toEqual({ page: "queue" });
  });
});
