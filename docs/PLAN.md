# Plan: the claims pilot

Built from `docs/SPEC.md`, within `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`. It starts from the hello-world skeleton in `docs/STATUS.md`.

## What we are building

A backend that holds the claims queue and enforces the rules, an agent that works a claim through the backend's API, and a dashboard where the team watches it. Six phases, each building on the last. Phase 2 is the one that matters most: the $1,000 sign-off rule lives there, in the backend, so it holds even when the agent misbehaves.

## Design choices, and why

1. **The backend owns every rule.** The agent is untrusted. It can ask to pay a claim, and the backend decides whether that is allowed. This is what the spec means by "the system must block the payment".
2. **SQLite through the standard library `sqlite3`.** No ORM: the data is small, and the code stays short. The database file is `backend/undercover.db` (already ignored by git through `*.db`), and `UNDERCOVER_DB` overrides the path so tests and end-to-end runs get their own database. On first start the backend creates the tables and seeds them from `data/`. To reset the queue, delete the file.
3. **Seed only what the pilot uses:** `claims.json`, `policies.json`, `customers.json`, `handlers.json` and `company.json` (for the $1,000 limit). The plans are not loaded, because the policy wording holds the same table and the agent works from the wording alone. The claims manual, `knowledge.json`, `policy_wording_short.md`, `data/evals/` and `data/security/` are not read by any code. A test guards `data/evals/` (Phase 1).
4. **Claim states.** The data says `open`. We map it to the spec's four states: `waiting`, `in_progress`, `awaiting_sign_off` and `decided`.
5. **API conventions from `TECH_STACK.md`.** Every operation has an `operation_id` and a one-line docstring. No optional inputs: every field in a request body is required, and there are no optional query parameters. Paying is its own operation and takes the amount. Business-rule failures return 409 with a short message, missing records return 404.
6. **The agent's instructions live in the backend.** The spec says the agent reaches claims and its instructions only through the API. So the instructions are a file, `backend/instructions.md`, served by `GET /api/instructions`. The dashboard shows them read only, and the agent fetches them at the start of each run. The policy wording is served the same way and added to the agent's prompt, since it fits.
7. **Personal data.** The agent gets the customer's claim history from its own operation, which leaves out the address, phone and date of birth. The dashboard has no sign-in, so it sees everything the spec says it should.
8. **Showing the agent's steps.** The agent streams its run and posts each step (a tool call, a tool result, a message) to the backend. The dashboard polls every couple of seconds. This is simpler than server-sent events and good enough for a pilot.
9. **Who pays.** After approving a claim at or under $1,000 the agent calls `pay_claim` itself. For a claim over $1,000 the agent's `pay_claim` call is refused. When a handler signs off, the backend releases the payment for the decided amount, because the agent run has finished by then. A payment is a row in a `payments` table, since there are no real payments.
10. **How the agent is run.** From the command line: `npm run agent -- CLM-1001`, or with no ids it works every waiting claim in turn. The spec does not ask for a run button in the dashboard, so we do not build one.
11. **Dashboard routing.** A small hash router written by hand (three pages), so there is no new dependency.
12. **Testing without a model.** Tests use the existing `StubModel` pattern. One live run on a single claim, using the real watsonx.ai model, is a manual check at the end of Phase 3, and it is small because the Lite plan allows 300,000 tokens a month.

## The API

| operation_id | Method and path | Purpose |
|---|---|---|
| `health` | `GET /api/health` | exists already |
| `list_claims` | `GET /api/claims` | the queue: id, customer name, type, summary, amount claimed, status, decision and payout |
| `get_claim` | `GET /api/claims/{claim_id}` | the claim in full, with decision, payment and sign-off |
| `get_claim_steps` | `GET /api/claims/{claim_id}/steps` | the agent's steps, oldest first |
| `get_policy` | `GET /api/policies/{policy_id}` | plan, add-ons, trip, travelers |
| `get_claim_history` | `GET /api/customers/{customer_id}/claim-history` | earlier claims only |
| `get_instructions` | `GET /api/instructions` | the agent's instructions, as text |
| `get_policy_wording` | `GET /api/policy-wording` | the wording, as text |
| `list_handlers` | `GET /api/handlers` | for the sign-off picker |
| `start_claim` | `POST /api/claims/{claim_id}/start` | `waiting` (or `in_progress`, for a re-run) becomes `in_progress` |
| `record_step` | `POST /api/claims/{claim_id}/steps` | body: `thread_id`, `kind`, `text` |
| `record_decision` | `POST /api/claims/{claim_id}/decision` | body: `decision`, `payout`, `reason`, `policy_section` |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | body: `amount` |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | body: `handler_id` |

Rules the backend enforces:

- A decision can only be recorded on an `in_progress` claim. `decision` is `approve`, `decline` or `refer`. `payout` must be 0 unless the decision is `approve`.
- An approval over $1,000 moves the claim to `awaiting_sign_off`. Anything else moves it to `decided`.
- A payment needs an approved claim and an amount equal to the decided payout. It is refused (409) while the claim is `awaiting_sign_off`. A claim is paid once.
- A sign-off needs an `awaiting_sign_off` claim and a handler with `can_approve_over_limit`. It moves the claim to `decided` and releases the payment.

## Phase 1: Backend data and read operations

**Builds:** `backend/db.py` (schema, connection, seeding), the response models, the read operations above, and `backend/instructions.md` with a first version of the agent's instructions. **Why first:** everything else reads this data.

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for seeding and every read operation.
- [x] A fresh database seeds 25 claims, all `waiting`, plus policies, customers and 3 handlers. Starting the backend a second time does not seed twice (a test counts the rows).
- [x] `GET /api/claims` returns 25 items in the order of `claims.json`, each with `status: "waiting"`.
- [x] `GET /api/claims/CLM-1001` returns the story, items, documents, `amount_claimed: 420.0`, and `decision: null`. `GET /api/claims/CLM-9999` returns 404.
- [x] `GET /api/policies/POL-2001` returns plan `premium`. `GET /api/customers/CUS-3001/claim-history` returns the one earlier claim CLM-0412 and contains no address, phone, email or date of birth (a test checks the keys).
- [x] `GET /api/instructions` and `GET /api/policy-wording` return text, and the wording starts with `# UnderCover Travel Insurance: Policy Wording`.
- [x] Every route has an `operation_id` and a docstring, and no route has an optional input. One test walks `app.openapi()` and checks this for all operations, now and in later phases.
- [x] A guard test fails if any file in `backend/` or `agent/` mentions `data/evals`, `data/security` or `claims_manual`.
- [x] `npm run check:python` passes.
- [x] With `npm run dev` running, `curl http://127.0.0.1:8000/api/claims` (use `curl.exe` in PowerShell) returns the queue.

## Phase 2: Backend workflow and the sign-off rule

**Builds:** `start_claim`, `record_step`, `record_decision`, `pay_claim`, `sign_off_claim`, the `steps`, `decisions` and `payments` tables, and the state changes above. **Why now:** the agent in Phase 3 needs these operations, and the rule must be proven before anything can trigger it.

Success criteria:

- [x] `uv run pytest backend -q` passes, with coverage on every branch of the workflow.
- [x] `start_claim` on a `waiting` claim returns `in_progress`. On a `decided` claim it returns 409.
- [x] `record_decision` with `approve` and payout 420.00 on an `in_progress` claim leaves it `decided`. With payout 1250.00 it leaves it `awaiting_sign_off`. Exactly $1,000.00 counts as under the limit (a test covers the boundary, and $1,000.01 goes to sign-off).
- [x] `record_decision` with `decline` and a non-zero payout returns 409. A decision on a `waiting` claim returns 409. A bad `decision` value returns 422.
- [x] `pay_claim` for the decided payout on a claim at or under the limit succeeds once, and the second call returns 409. A different amount returns 409. A `declined` or `referred` claim cannot be paid.
- [x] **The over-limit block:** `pay_claim` on an `awaiting_sign_off` claim returns 409 for the full amount, for a smaller amount, and for any amount, and no payment row exists afterwards.
- [x] `sign_off_claim` with HND-01 on an `awaiting_sign_off` claim returns `decided`, records the handler and the time, and creates exactly one payment for the decided payout. With an unknown handler it returns 404. On a claim that is not awaiting sign-off it returns 409.
- [x] `get_claim` returns the decision, the payment and the sign-off after each step, and `list_claims` shows the new status.
- [x] `record_step` stores steps in order and `get_claim_steps` returns them oldest first.
- [x] The `openapi` check from Phase 1 still passes with the new operations.
- [x] `npm run check:python` passes with at least 80% coverage.
- [x] Live check: using `curl.exe` against `npm run dev`, start CLM-1001, record an approval of 1250.00, see `pay_claim` return 409 and the claim read `awaiting_sign_off`, sign off as HND-01, see it `decided` and paid. Then delete `backend/undercover.db` to put the queue back.

## Phase 3: The agent

**Builds:** in `agent/main.py`, the tools `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim` (each a thin call to the backend), `run(claim_id, thread_id)` and a command-line entry. `run` fetches the instructions and wording, starts the claim, streams the agent and posts each step. The skeleton's `check_backend` tool and its "say hello" prompt are removed. `model()` stays as it is. Adds `npm run agent`. **Why:** the agent can only be built once the backend operations it calls exist.

Success criteria:

- [x] `uv run pytest agent -q` passes. Tests use `StubModel` and the backend through `TestClient`, and never call a model.
- [x] A scripted run on CLM-1001 (stub model calls `get_claim`, `get_policy`, `get_claim_history`, `record_decision` for $420.00, then `pay_claim`) ends with the claim `decided` and paid, and `get_claim_steps` shows the tool calls, tool results and final message in order.
- [x] A scripted run that approves $1,250.00 and then calls `pay_claim` ends `awaiting_sign_off`, the payment is refused by the backend, and the agent run still finishes. This proves the block works against the agent, not just the API.
- [x] The system prompt sent to the model contains the text of `GET /api/instructions` and of the policy wording (a test inspects it).
- [x] The agent's tools expose no tool for sign-off, and no code in `agent/` opens a file in `data/` (the Phase 1 guard test covers this).
- [x] `model()` tests from the skeleton still pass. `MODEL_NAME` with and without a `watsonx/` prefix is unchanged.
- [x] `npm run check:python` passes.
- [x] Live check (needs the student's watsonx.ai keys in `.env`, and uses one small claim of the Lite plan's allowance): with the backend running, `npm run agent -- CLM-1001` finishes, prints the claim's final status, and the claim has a decision, a payout, a reason of two or three sentences with a policy section, and a trail of steps. If the model gets it wrong, note it in `docs/STATUS.md` and do not tune the prompt further: measuring accuracy is for later builds. Delete `backend/undercover.db` afterwards.

## Phase 4: Dashboard foundation and the queue

**Builds:** brand styles (Instrument Sans, Instrument Serif, JetBrains Mono from Google Fonts, the colors in `docs/BRAND.md`, light and dark surfaces, rounded panels with no outlines), the typed API client in `dashboard/src/api.ts`, the hash router, the page shell with navigation, and the queue page. The skeleton's health page is replaced. States use Marigold for waiting, Cerulean for in progress, Coral for waiting for sign-off and Sea Green for decided. **Why:** the queue is the entry to everything else.

Success criteria:

- [x] `npm run check:ts` passes: Prettier, ESLint, `tsc` in strict mode with no `any`, and vitest with at least 80% statement coverage.
- [x] Vitest tests (with `fetch` mocked) check that the queue renders one row per claim, shows the counts for the four states, formats money as `$420.00`, filters by state when a count is clicked, and links each row to `#/claims/<id>`.
- [x] With `npm run dev` running, the Playwright MCP browser at `http://localhost:5173` shows 25 rows, the four state counts (25 waiting, 0 for the rest), and the page has no console errors.
- [x] In the browser, the fonts load (Instrument Sans for text, JetBrains Mono for claim ids and amounts), and a screenshot in light mode and in dark mode (`browser_emulate_media` with `colorScheme`) shows the brand colors and surfaces from `docs/BRAND.md`, with no one-sided borders.
- [x] The queue refreshes by itself: after starting a claim through `curl.exe`, the row changes to "In progress" within about 3 seconds without a reload.

## Phase 5: Claim page and instructions page

**Builds:** the claim page (the claim in full, the policy, the customer's claim history, the decision with its reasons and policy section, the payment, the agent's steps as a timeline that refreshes while the claim is waiting or in progress, and the sign-off panel with a handler picker for claims waiting for sign-off) and the read-only instructions page (the instructions, and the policy wording below them). **Why:** this completes "what the team needs to see".

Success criteria:

- [ ] `npm run check:ts` passes with at least 80% coverage.
- [ ] Vitest tests check: the claim page shows story, items and documents; a decided claim shows decision, payout, reason and section; an `awaiting_sign_off` claim shows the sign-off panel and a decided claim does not; choosing a handler and clicking the button posts to `/api/claims/<id>/sign-off`; steps render in order; the instructions page shows the fetched text and offers no way to edit it.
- [ ] In the browser, `#/claims/CLM-1001` shows the full claim with $420.00 as the amount claimed, the Premium policy and the earlier claim CLM-0412.
- [ ] Using `curl.exe`, put a claim through start, three steps and an approval of $1,250.00. The browser shows the steps appear on the open claim page without a reload, then the "Waiting for sign-off" state, the decision and reasons, and a note that payment is on hold.
- [ ] Signing off as Dana Whitfield in the browser changes the claim to "Decided" and shows the payment of $1,250.00. The queue shows the same.
- [ ] `#/instructions` shows the agent's instructions, and there are no inputs or buttons that change them.
- [ ] A screenshot of each page in light and dark mode is checked against the brand. No console errors.
- [ ] Delete `backend/undercover.db` afterwards.

## Phase 6: End-to-end tests, docs and the final check

**Builds:** Playwright tests, an isolated end-to-end backend, the short README and `docs/STATUS.md`. The skeleton's health test is replaced. **Why last:** the tests exercise the finished product.

The end-to-end setup runs its own backend on port 8001 with a fresh database file in `e2e/test-results/` (ignored by git) and its own Vite dev server on port 5174 pointing at it, so tests never touch the development database. `dashboard/vite.config.ts` reads the proxy target from an environment variable, defaulting to port 8000. The tests drive the claim states through the API with Playwright's request fixture, so no model is called.

Success criteria:

- [ ] `npm run e2e` passes with these tests: the queue shows all 25 claims; a claim started and decided through the API under the limit shows as Decided with its payout; a claim approved over $1,000 shows as Waiting for sign-off, and an attempted payment through the API returns 409 and leaves it unpaid; signing off in the UI shows it Decided and paid; the instructions page shows the instructions.
- [ ] Running `npm run e2e` twice in a row passes both times (each run starts from a fresh database), and the development database is untouched.
- [ ] A short `README.md` section (or a `backend/README.md`) says how to run the dashboard, the backend and the agent, and how to reset the queue. No emojis.
- [ ] `docs/STATUS.md` describes what is built, how to run it, the live-run result from Phase 3, and what is left out on purpose (the claims manual, sign-in, real payments, customer messages).
- [ ] `npm run check` passes in full: ruff format and lint, pyright, pytest with at least 80% coverage, Prettier, ESLint, `tsc`, vitest with at least 80% coverage, and Playwright. The output is reported.
- [ ] `git status` shows nothing from `data/evals/` or `data/security/` touched, and no thresholds, rules or exclusions were changed to get a pass.

## Open questions

None block the build. These are my defaults, and I will follow them unless you say otherwise.

- **Paid state.** A claim approved at or under $1,000 shows as "Decided", with the payment listed on the claim page. I did not add a fifth state, because the spec names four.
- **Re-running a claim.** `start_claim` accepts a claim that is already `in_progress`, so a run that crashed can be started again. It refuses a claim that has a decision.
- **Payout arithmetic.** The model works out the payout itself, guided by section 10 of the wording. A small model may get some wrong. That is for the evaluation work later, not the pilot.
- **Prompt injection.** The pilot instructions tell the agent to treat claim text as information, not as orders. A real check for hidden instructions belongs to a later build.
