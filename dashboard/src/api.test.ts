import { afterEach, expect, it, vi } from "vitest";
import {
  getClaim,
  getClaims,
  getHandlers,
  getHistory,
  getInstructions,
  getPolicy,
  getPolicyWording,
  getSteps,
  signOff,
} from "./api";
import { stubApi } from "./testUtils";

afterEach(() => {
  vi.unstubAllGlobals();
});

it("reads each operation from its path", async () => {
  const fetchMock = stubApi({
    "/api/claims": [],
    "/api/claims/CLM-1001": { claim_id: "CLM-1001" },
    "/api/claims/CLM-1001/steps": [],
    "/api/policies/POL-2001": { policy_id: "POL-2001" },
    "/api/customers/CUS-3001/claim-history": { previous_claims: [] },
    "/api/handlers": [],
    "/api/instructions": "the instructions",
    "/api/policy-wording": "the wording",
  });
  expect(await getClaims()).toEqual([]);
  expect((await getClaim("CLM-1001")).claim_id).toBe("CLM-1001");
  expect(await getSteps("CLM-1001")).toEqual([]);
  expect((await getPolicy("POL-2001")).policy_id).toBe("POL-2001");
  expect((await getHistory("CUS-3001")).previous_claims).toEqual([]);
  expect(await getHandlers()).toEqual([]);
  expect(await getInstructions()).toBe("the instructions");
  expect(await getPolicyWording()).toBe("the wording");
  expect(fetchMock).toHaveBeenCalledTimes(8);
});

it("posts a sign-off with the handler", async () => {
  const fetchMock = stubApi({ "/api/claims/CLM-1003/sign-off": {} });
  await signOff("CLM-1003", "HND-01");
  const init = fetchMock.mock.calls[0][1];
  expect(init?.method).toBe("POST");
  expect(init?.body).toBe(JSON.stringify({ handler_id: "HND-01" }));
});

it("fails when the backend says no", async () => {
  stubApi({});
  await expect(getClaims()).rejects.toThrow("/api/claims returned 404");
});
