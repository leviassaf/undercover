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

test("the instructions page shows the instructions and no controls", async ({
  page,
}) => {
  await page.goto("/#/instructions");
  await expect(
    page.getByText("Instructions for the UnderCover Agent"),
  ).toBeVisible();
  await expect(page.locator("input, textarea, select, button")).toHaveCount(0);
});
