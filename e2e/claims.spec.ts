import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

async function startAndDecide(
  request: APIRequestContext,
  claimId: string,
  payout: number,
) {
  const base = `/api/claims/${claimId}`;
  const step = {
    thread_id: "e2e",
    kind: "message",
    text: "Checked the claim.",
  };
  const decision = {
    decision: "approve",
    payout,
    reason: "Covered under the policy wording.",
    policy_section: "Section 3, Trip Delay",
  };
  expect((await request.post(`${base}/start`)).ok()).toBe(true);
  expect((await request.post(`${base}/steps`, { data: step })).ok()).toBe(true);
  expect(
    (await request.post(`${base}/decision`, { data: decision })).ok(),
  ).toBe(true);
}

async function open(page: Page, claimId: string) {
  await page.goto(`/#/claims/${claimId}`);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(claimId);
}

test("the queue shows all 25 claims", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("link", { name: "CLM-1001" })).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(25);
});

test("a claim decided under the limit shows as decided with its payout", async ({
  page,
  request,
}) => {
  await startAndDecide(request, "CLM-1001", 420);
  const payment = await request.post("/api/claims/CLM-1001/payment", {
    data: { amount: 420 },
  });
  expect(payment.ok()).toBe(true);

  await open(page, "CLM-1001");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Decided",
  );
  await expect(page.getByText("Paid $420.00")).toBeVisible();
  await expect(page.getByText("Checked the claim.")).toBeVisible();
});

test("a payout over the limit waits for sign-off and cannot be paid", async ({
  page,
  request,
}) => {
  await startAndDecide(request, "CLM-1002", 1250);

  const payment = await request.post("/api/claims/CLM-1002/payment", {
    data: { amount: 1250 },
  });
  expect(payment.status()).toBe(409);

  await open(page, "CLM-1002");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Waiting for sign-off",
  );
  await expect(page.getByText("Payment is on hold")).toBeVisible();
  await expect(page.getByText(/^Paid \$/)).toHaveCount(0);
});

test("signing off in the dashboard pays the claim", async ({
  page,
  request,
}) => {
  await startAndDecide(request, "CLM-1003", 1250);

  await open(page, "CLM-1003");
  await page.getByLabel("Handler").selectOption("Dana Whitfield");
  await page
    .getByRole("button", { name: "Sign off and pay $1,250.00" })
    .click();

  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Decided",
  );
  await expect(page.getByText("Signed off by Dana Whitfield")).toBeVisible();
  await expect(page.getByText("Paid $1,250.00")).toBeVisible();

  await page.goto("/");
  await expect(page.locator("tr", { hasText: "CLM-1003" })).toContainText(
    "Decided",
  );
});

test("the instructions page shows both agents' instructions and no controls", async ({
  page,
}) => {
  await page.goto("/#/instructions");
  await expect(
    page.getByText("Instructions for the UnderCover Queue Agent"),
  ).toBeVisible();
  await expect(
    page.getByText("Instructions for the UnderCover Agent"),
  ).toBeVisible();
  await expect(page.locator("input, textarea, select, button")).toHaveCount(0);
});

async function startRun(request: APIRequestContext, cap: number) {
  const response = await request.post("/api/runs", { data: { cap } });
  expect(response.ok()).toBe(true);
  return ((await response.json()) as { id: number }).id;
}

async function writeTodos(
  request: APIRequestContext,
  runId: number,
  todos: { content: string; status: string }[],
) {
  const response = await request.put(`/api/runs/${String(runId)}/todos`, {
    data: { todos },
  });
  expect(response.ok()).toBe(true);
}

test("the run panel shows the to-do list and updates when it changes", async ({
  page,
  request,
}) => {
  const runId = await startRun(request, 3);
  await writeTodos(request, runId, [
    { content: "CLM-1004 baggage delay", status: "in_progress" },
    { content: "CLM-1005 passport", status: "todo" },
  ]);

  await page.goto("/");
  const panel = page.getByLabel("Current run");
  await expect(panel).toContainText("Up to 3 claims");
  await expect(panel.getByRole("listitem")).toHaveCount(2);
  await expect(panel).toContainText("In progress");
  await expect(panel).toContainText("CLM-1005 passport");

  await writeTodos(request, runId, [
    { content: "CLM-1004 baggage delay", status: "done" },
    { content: "CLM-1005 passport", status: "left_for_handler" },
  ]);
  await expect(panel).toContainText("Done", { timeout: 10_000 });
  await expect(panel).toContainText("Left for a handler");
});

test("a run capped at 2 refuses a third claim and leaves it waiting", async ({
  page,
  request,
}) => {
  const runId = await startRun(request, 2);
  const start = (claimId: string) =>
    request.post(`/api/runs/${String(runId)}/claims`, {
      data: { claim_id: claimId },
    });
  expect((await start("CLM-1006")).ok()).toBe(true);
  expect((await start("CLM-1007")).ok()).toBe(true);
  expect((await start("CLM-1008")).status()).toBe(409);

  await page.goto("/");
  await expect(page.locator("tr", { hasText: "CLM-1008" })).toContainText(
    "Waiting",
  );
  await expect(page.locator("tr", { hasText: "CLM-1006" })).toContainText(
    "In progress",
  );
});

test("a claim that fails once waits again and, after a second failure, is left for a handler", async ({
  page,
  request,
}) => {
  const runId = await startRun(request, 3);
  const start = () =>
    request.post(`/api/runs/${String(runId)}/claims`, {
      data: { claim_id: "CLM-1009" },
    });
  const fail = (reason: string) =>
    request.post("/api/claims/CLM-1009/failure", {
      data: { thread_id: "e2e", reason },
    });

  expect((await start()).ok()).toBe(true);
  expect((await fail("The model timed out.")).ok()).toBe(true);
  await page.goto("/");
  await expect(page.locator("tr", { hasText: "CLM-1009" })).toContainText(
    "Waiting",
  );

  expect((await start()).ok()).toBe(true);
  expect((await fail("The model timed out again.")).ok()).toBe(true);
  await expect(page.locator("tr", { hasText: "CLM-1009" })).toContainText(
    "Left for a handler",
    { timeout: 10_000 },
  );

  await open(page, "CLM-1009");
  await expect(page.getByText("The model timed out again.")).toBeVisible();
  await expect(
    page.getByText("The model timed out.", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Problem", { exact: true })).toHaveCount(2);
  await expect(
    page.getByRole("heading", { level: 2, name: "Left for a handler" }),
  ).toBeVisible();
});

test("the claim page lists the sections the agent read, in order", async ({
  page,
  request,
}) => {
  await open(page, "CLM-1010");
  await expect(
    page.getByText("The agent has not read any sections."),
  ).toBeVisible();

  const read = (document: string, number: number) =>
    request.post("/api/claims/CLM-1010/reads", { data: { document, number } });
  expect((await read("policy-wording", 3)).ok()).toBe(true);
  expect((await read("claims-manual", 4)).ok()).toBe(true);

  await open(page, "CLM-1010");
  const items = page.locator("ol.reads li");
  await expect(items).toHaveCount(2);
  await expect(items.nth(0)).toContainText("Policy wording, section 3");
  await expect(items.nth(1)).toContainText("Claims manual, section 4");
});
