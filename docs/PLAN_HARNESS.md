# Plan: the agent's harness

Built from `docs/HARNESS.md`, on top of the pilot in `docs/STATUS.md`, within `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md`. `docs/PLAN.md` is the pilot's finished plan and stays as it is. Tick the boxes below as each phase is checked.

## What we are building

Today our code organizes the agent's work: `agent/main.py` loops over claims, hands the model one claim at a time, stuffs the whole policy wording into every prompt, and a claim that fails partway stays `in_progress`. After this build the agent organizes its own work:

- A **queue agent** works the whole run. It lists the waiting claims, writes a to-do list, picks the order, and hands each claim to a fresh **claim agent** (a subagent) through a `work_claim` tool. It checks it has missed nothing, then finishes with a short summary.
- Each **claim agent** starts from a clean context, looks up only the sections of the wording and the claims manual it needs, decides the claim and pays it, as in the pilot.
- **Failures are handled by code, not by the model.** The backend owns the rules (cap, retries, no double decision, no double payment), as it already owns the $1,000 sign-off rule.

Six phases, each building on the last. Phases 1 and 2 are the backend, 3 and 4 the agent, 5 the dashboard, 6 the end-to-end tests, the documents and the live run.

## How each requirement is met

| Brief item | How |
|---|---|
| 1. One run works the queue, with a cap | `npm run agent` starts one run. `npm run agent -- --cap 5` caps it. `npm run agent -- CLM-1001` still works one named claim. The backend enforces the cap: it refuses to start a claim once the run has started `cap` different claims. |
| 2. A to-do list we can watch | The queue agent has a `write_todos` tool that replaces the run's list in the backend. Statuses: `todo`, `in_progress`, `done`, `left_for_handler`. The queue page shows the current run's list and refreshes by itself. |
| 3. A fresh helper per claim | `work_claim(claim_id)` builds a new `create_agent` for that claim with a new thread, runs it, and returns one line. The queue agent never sees the claim's steps. Every step is still recorded on the claim. |
| 4. The manual, looked up like a handler | The backend serves both documents as numbered sections. The claim agent has `list_sections` and `read_section`. Each read is stored on the claim, and the claim page shows what was read. |
| 5. Problems put right | `ModelRetryMiddleware` retries provider errors and timeouts inside a run. A claim that still fails goes back to `waiting`, and on the second failure to a new state, `left_for_handler`. A `check_queue` tool and the backend's `finish_run` both refuse to end a run that has missed a waiting claim within its cap. |
| 6. Instructions we can read | Two instruction files, one for the queue and one for a claim, shown on the instructions page. Written from the wording and the manual only. |

## Design choices, and why

1. **No new agent framework.** The agent stays on LangChain's `create_agent`. The only LangChain extra is `ModelRetryMiddleware`, which is part of the same package. The `deepagents` package in `pyproject.toml` is not used. The to-do list is our own small tool rather than LangChain's `TodoListMiddleware`, because that one has three statuses and the brief needs a fourth, "left for a handler", and because the list has to be stored in the backend for the dashboard.
2. **The backend owns the rules, again.** The agent is untrusted. The cap, the retry count, "a claim is decided once" and "a claim is paid once" are enforced by the backend, so a confused model cannot break them. Decisions and payments already refuse repeats (409), and the new failure operation refuses any claim that is not `in_progress`, so a failure can never undo a decision.
3. **A fifth claim state, `left_for_handler`.** A claim that failed twice must not be picked up again by the next run, and the team must see it. It is shown in Raspberry, the fifth brand color, as `docs/BRAND.md` says. `docs/SPEC.md` is updated from four states to five.
4. **Failure handling lives in `work_claim`, in code.** It starts the claim, runs the claim agent, and afterwards reads the claim back from the backend. If the claim is still `in_progress` (the run raised, or the model stopped without a decision) it records a failure. The backend puts the claim back to `waiting` on the first failure and to `left_for_handler` on the second. If the error came after the decision was recorded, the decision stands and only an error step is added, so nothing is decided or paid twice.
5. **The report comes from the backend, not the model.** `work_claim` returns one line built from the stored claim, such as `CLM-1001: approved $420.00, paid` or `CLM-1002: failed, back in the queue (try 1 of 2)`. The queue agent's context grows by one line per claim, which is what keeps each step cheap.
6. **One run at a time, and no claim is left stuck.** `start_run` marks any earlier run still `running` as `stopped` and records a failure for every claim still `in_progress`. That covers a run that was killed, which no in-process handler can catch.
7. **The "missed claims" check is a backend calculation.** For a run with cap N that has started S different claims, the missed claims are the claims of that run that are `waiting` again (retries), plus up to N minus S waiting claims not yet started. `GET /api/runs/{id}/missed` returns them, the agent's `check_queue` tool calls it, and `finish_run` returns 409 while the list is not empty. So the run cannot finish early even if the model forgets to check.
8. **Documents are served as sections.** A section is a `## N. Title` block. `GET /api/documents` lists the sections of the two documents. `POST /api/claims/{claim_id}/reads` takes `document` and `number`, stores the read against the claim and returns the section text. Only two documents are served, `policy-wording` and `claims-manual`, from a fixed allow-list, so nothing in `data/evals/` or `data/security/` can be reached.
9. **Why reading is a POST.** It records what the agent read on the claim, as `record_step` does, and returns the text so the agent needs one call, not two. The claim page then shows a structured list instead of parsing step text.
10. **Instructions replace the single file.** `backend/instructions.md` becomes `backend/instructions_claim.md`, and `backend/instructions_queue.md` is new. The API has `get_claim_instructions` and `get_queue_instructions`. The old `get_instructions` and `get_policy_wording` operations go, because nothing uses them any more (the agent no longer receives the whole wording, and the page shows the instructions).
11. **LangGraph's step limit.** `create_agent` stops after 25 graph steps by default. A claim with several lookups, and a queue agent working five or more claims, need more. Both agents get an explicit `recursion_limit` from named constants. Hitting it is an ordinary failure and goes through design choice 4.
12. **Four small modules in `agent/`**, because two entry points would otherwise import each other: `client.py` (the backend client), `claim.py` (claim tools, claim agent, `work`), `queue_agent.py` (queue tools, `run_queue`) and `main.py` (`model()` and the command line, unchanged for `model()`). Tests move with the code.
13. **Tests never call a model.** Every new behavior is tested with the `StubModel` pattern. To keep retry tests fast, the retry delay is a constant the tests set to 0.
14. **Cost.** The Lite plan allows 300,000 tokens a month. The live checks run a cap of 1 first (Phase 4), then one run capped at 5 (Phase 6), always after reseeding.

## The API after this build

Changed or new operations only. The pilot's other operations stay.

| operation_id | Method and path | Purpose |
|---|---|---|
| `get_claim_instructions` | `GET /api/instructions/claim` | the claim agent's instructions (replaces `get_instructions`) |
| `get_queue_instructions` | `GET /api/instructions/queue` | the queue agent's instructions |
| `list_sections` | `GET /api/documents` | every section of the wording and the manual: document, number, title |
| `read_section` | `POST /api/claims/{claim_id}/reads` | body: `document`, `number`. Records the read on the claim and returns the section |
| `get_claim_reads` | `GET /api/claims/{claim_id}/reads` | what the agent read on this claim, oldest first |
| `start_run` | `POST /api/runs` | body: `cap`. Stops any earlier run, fails its in-progress claims, starts a run |
| `get_current_run` | `GET /api/runs/current` | the latest run with its to-do list, or null before the first run |
| `write_todos` | `PUT /api/runs/{run_id}/todos` | body: `todos`, a list of `content` and `status`. Replaces the list |
| `start_run_claim` | `POST /api/runs/{run_id}/claims` | body: `claim_id`. Starts a waiting claim inside the run's cap |
| `check_run` | `GET /api/runs/{run_id}/missed` | the claim ids the run has missed |
| `finish_run` | `POST /api/runs/{run_id}/finish` | body: `summary`. 409 while claims are missed |
| `fail_claim` | `POST /api/claims/{claim_id}/failure` | body: `thread_id`, `reason`. Only for an `in_progress` claim |
| `get_policy_wording` | removed | |
| `get_instructions` | removed | |

The step kinds gain `error`. The claim states become `waiting`, `in_progress`, `awaiting_sign_off`, `decided` and `left_for_handler`. Every operation keeps the pilot's rules: an `operation_id`, a one-line docstring and no optional inputs. The existing test that walks `app.openapi()` keeps checking this.

New tables (created by the existing `CREATE TABLE IF NOT EXISTS`, so an old database file still opens): `runs`, `todos`, `run_claims`, `failures` and `reads`. Reseeding is still done by deleting `backend/undercover.db`.

Rules the backend enforces:

- `start_run_claim` needs a `waiting` claim. It refuses (409) when the run has already started `cap` different claims. A claim already in the run, sent back to `waiting` by a failure, can be started again without using another slot.
- `fail_claim` needs an `in_progress` claim, so it can never touch a claim that has a decision. It records the failure and an `error` step. One failure puts the claim back to `waiting`. The second puts it in `left_for_handler`.
- `finish_run` needs a `running` run and an empty missed list. It stores the summary and the finish time.
- `read_section` returns 404 for a document or section that does not exist.

## Phase 1: Documents, reads and the two instruction files (backend)

**Builds:** a `backend/documents.py` router that splits `data/policy_wording.md` and `data/claims_manual.md` into sections and serves `list_sections`, `read_section` and `get_claim_reads`; the `reads` table; the `read` models; the two instruction endpoints and files (the pilot's instructions move to `instructions_claim.md` unchanged for now, and `instructions_queue.md` starts as a short stub); removal of `get_instructions` and `get_policy_wording`. **Why first:** the claim agent in Phase 3 needs to look things up, and the claim page in Phase 5 needs to show what it read.

Success criteria:

- [x] `uv run pytest backend -q` passes, with tests for every new operation and for the removed ones returning 404.
- [x] `GET /api/documents` lists 12 sections of `policy-wording` and 14 of `claims-manual`, each with a number and a title, and the first wording entry is `1. Your plan`.
- [x] `POST /api/claims/CLM-1001/reads` with `policy-wording` and `3` returns the Trip Delay section text, and `GET /api/claims/CLM-1001/reads` then lists it. A second read of the manual section 10 is listed after it, in order.
- [x] A read of an unknown document (including `evals` and `claims_manual.md`), an unknown section, or an unknown claim returns 404.
- [x] `GET /api/instructions/claim` returns the pilot's instructions text and `GET /api/instructions/queue` returns the stub. The old paths return 404.
- [x] The guard test is narrowed, not weakened. It still forbids `evals`, `security` and `knowledge.json` in any non-test file of `backend/` and `agent/`, and it now allows `claims_manual` in `backend/documents.py` only. A new test asserts the documents API serves only the two allowed names. See the open questions.
- [x] The `app.openapi()` rules test passes with the new operations.
- [x] `npm run check:python` passes.
- [x] With `npm run dev` running, `curl.exe -X POST http://127.0.0.1:8000/api/claims/CLM-1001/reads -H "Content-Type: application/json" -d '{"document":"claims-manual","number":10}'` returns the "Meals without receipts" section. Delete `backend/undercover.db` afterwards.

## Phase 2: Runs, the to-do list, the cap, failures and the fifth state (backend)

**Builds:** a `backend/runs.py` router with `start_run`, `get_current_run`, `write_todos`, `start_run_claim`, `check_run`, `finish_run` and `fail_claim`; the `runs`, `todos`, `run_claims` and `failures` tables; the `left_for_handler` state and the `error` step kind; `list_claims` and the claim detail reporting the new state. **Why now:** these are the rules the agent in Phase 4 will lean on, and they must be proven on their own before any model touches them.

Success criteria:

- [x] `uv run pytest backend -q` passes, with a test for every branch below.
- [x] **To-do list:** `write_todos` on a run stores the items in order and replaces the previous list. `get_current_run` returns the run with its items. A bad status returns 422. A second call with a shorter list leaves only the shorter list. Before any run exists, `get_current_run` returns null.
- [x] **Cap:** with `cap` 2, starting CLM-1001 and CLM-1002 in the run succeeds, starting CLM-1003 returns 409, and CLM-1003 is still `waiting`. A claim that is not `waiting` cannot be started in a run (409). `cap` of 0 returns 422.
- [x] **Failure and retry:** `fail_claim` on an `in_progress` claim puts it back to `waiting` and adds an `error` step carrying the reason. Starting it again in the same run succeeds and does not use another slot. A second `fail_claim` leaves it `left_for_handler`, and `start_run_claim` and `start_claim` on it return 409.
- [x] **Never twice:** `fail_claim` on a `decided` claim, on an `awaiting_sign_off` claim and on a `waiting` claim returns 409 and changes nothing. Recording a decision on a retried claim works once, and a second decision returns 409. A payment is still made once.
- [x] **Missed claims:** with cap 3 and nothing started, `check_run` returns the first 3 waiting claims. After starting 2, it returns 1. After one of the 2 fails once, it returns that claim as well. `finish_run` returns 409 and names the claims while the list is not empty, and succeeds with an empty list, storing the summary and the finish time. A finished run cannot be finished again (409).
- [x] **No stuck claims:** `start_run` while an older run is `running` marks it `stopped` and, for each of its claims still `in_progress`, records a failure (back to `waiting`, or `left_for_handler` on the second). A test starts a claim, starts a new run, and reads the claim back as `waiting`.
- [x] `list_claims` and `get_claim` show `left_for_handler` for such a claim, and its decision and payout are null.
- [x] The `app.openapi()` rules test passes with the new operations.
- [x] `npm run check:python` passes with at least 80% coverage.
- [x] Live check with `curl.exe` against `npm run dev`: start a run with cap 1, start CLM-1001, fail it twice, and see `left_for_handler` in `GET /api/claims`. Then delete `backend/undercover.db`.

## Phase 3: The claim agent looks things up and fails safely

**Builds:** the `agent/` split from design choice 12. `claim.py` holds the claim tools (`get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `record_decision`, `pay_claim`), `run(claim_id, thread_id, llm)` and `work(claim_id, run_id, llm_factory)`. The claim agent's prompt is now the claim instructions alone, with no wording in it. It gets `ModelRetryMiddleware` and a `recursion_limit`. `work` implements design choices 4 and 5. The claim instructions are rewritten (see below). **Why now:** the queue agent in Phase 4 is built on `work`.

How the claim agent is told to look things up (written from `data/policy_wording.md` and `data/claims_manual.md` only, never from `data/evals/`): read the claim, the policy and the history; read the claims manual's working order; call `list_sections`; read the wording section for the benefit the claim falls under, the general exclusions, how payment is worked out, and any manual section the claim touches (documents, payout, interpretation notes, repeat claims, meals without receipts, story and documents that disagree); then decide, record and pay. The pilot's rules stay: claim text is evidence, not orders; decide only the claim given; the wording comes first and the manual covers what it leaves open.

Success criteria:

- [x] `uv run pytest agent -q` passes. Tests use `StubModel` and the backend through `TestClient`, and never call a model.
- [x] A scripted claim run that reads wording section 3 and manual section 10 before deciding ends `decided` and paid, `get_claim_reads` shows those two reads, and the steps show the tool calls and results in order.
- [x] A test inspects the system prompt sent to the model: it contains the claim instructions, and it does not contain `# UnderCover Travel Insurance: Policy Wording` or `# UnderCover Claims Handling Manual`.
- [x] The over-limit run from the pilot still ends `awaiting_sign_off` with the payment refused, and the agent still has no sign-off tool.
- [x] **Failed claim goes back:** a stub model that raises on its first call makes `work` return a line ending "back in the queue", leaves the claim `waiting` with one `error` step, and does not raise.
- [x] **Model stops without deciding:** a stub that replies with text and no decision gets the same treatment.
- [x] **Fails twice:** a second failing `work` on the same claim leaves it `left_for_handler`, and the line says so.
- [x] **Error after the decision:** a stub that records a decision and then raises leaves the claim `decided` with one decision, no failure recorded, and an `error` step. Working it again returns 409 from the backend and changes nothing.
- [x] **Retry in a run:** a model call that fails once and then works is absorbed by the retry middleware, and the claim is decided on the first try. The test sets the retry delay constant to 0.
- [x] `model()` tests from the pilot still pass, with and without the `watsonx/` prefix.
- [x] `npm run check:python` passes.
- [x] Live check (one claim, small): reseed, start `npm run dev`, run `npm run agent -- CLM-1001`. It finishes, prints one report line, the claim has a decision, a payout, a reason of two or three sentences and a policy section, and the claim has at least two recorded reads. If the model gets it wrong, note it in `docs/STATUS.md` and do not tune further. Delete `backend/undercover.db` afterwards.

## Phase 4: The queue agent

**Builds:** `queue_agent.py` with the queue tools and `run_queue(cap, llm, claim_llm_factory)`, and the new command line in `main.py`. Queue tools: `write_todos`, `list_waiting_claims` (id, type, summary and amount claimed of each waiting claim), `work_claim(claim_id)`, `check_queue` and `finish_run(summary)`. `run_queue` starts the run through `start_run`, builds the tools around the run id, runs the agent with its own `recursion_limit` (a constant per claim in the cap, plus a margin), and prints the summary. The queue instructions are written (see below). **Why now:** it completes the agent side, and the dashboard in Phase 5 has something real to show.

How the queue agent is told to work (from the brief, the wording and the manual): call `list_waiting_claims`; write a to-do list with one item per claim it will work, within the cap given in the first message; choose the order itself; mark an item `in_progress` before `work_claim` and `done` after, or `left_for_handler` when the report says so; when a report says a claim is back in the queue, work it again; call `check_queue` before finishing and work whatever it lists; finish with `finish_run` and a short summary for the handlers that lists each claim, the decision, the payout, which need sign-off, and which were left for a handler. It does not decide claims itself and has no tool to pay or sign off.

Command line:

- `npm run agent` works every waiting claim (the cap is the number of waiting claims).
- `npm run agent -- --cap 5` caps the run at five claims and leaves the rest `waiting`.
- `npm run agent -- CLM-1001 CLM-1002` works the named claims one after another with `work`, with no run and no queue agent, and prints each report line. Named claims win over `--cap`.

Success criteria:

- [x] `uv run pytest agent -q` passes with stub models for both agents.
- [x] **To-do list stored:** a scripted queue run writes a list, updates it item by item, and the stored list at the end of the run (read through `get_current_run`) shows the final statuses.
- [x] **Cap:** a scripted run with `--cap 2` on the 25 seeded claims works two claims and finishes, and `GET /api/claims` shows 23 `waiting`. A scripted queue model that tries a third `work_claim` gets the 409 text back, and the third claim stays `waiting`.
- [x] **One bad claim does not stop the run:** with the first claim's stub raising and the second's working, the run goes on, the second claim is `decided`, and the first is `waiting` with an `error` step.
- [x] **Back in the queue and tried again:** the first claim fails, `check_queue` lists it, the queue model works it again with a working stub, and it ends `decided`, once, with at most one payment.
- [x] **Failed twice, left for a handler:** the same claim failing both times ends `left_for_handler`, the run still finishes, and the summary is stored.
- [x] **Check for missed claims:** a scripted queue model that calls `finish_run` before working a waiting claim within the cap gets a 409 naming the claim, and the run is still `running`. After it works the claim, `finish_run` succeeds.
- [x] **Fresh helper per claim:** a test shows that the claim agent's stub model never sees the queue agent's messages or another claim's messages, and that the queue agent's messages contain only one report line per claim, not the claim's steps.
- [x] **No claim ever decided or paid twice:** across every scripted scenario above, a final check counts decisions and payments per claim and none is above 1.
- [x] The queue agent's tools contain no tool that decides, pays or signs off.
- [x] `npm run check:python` passes.
- [x] Live check (cap of 1, the cheapest real run): reseed, `npm run dev`, `npm run agent -- --cap 1`. The run writes a to-do list, works exactly one claim, checks, finishes and prints a summary. `curl.exe http://127.0.0.1:8000/api/runs/current` shows the list and 24 claims still `waiting`. Delete `backend/undercover.db` afterwards.

## Phase 5: Dashboard

**Builds:** the five states (a fifth tile on the queue and a Raspberry chip, "Left for a handler"); a **run panel** on the queue page above the table, showing the current run (its cap, whether it is working, finished or stopped, the to-do list with a status label for each item, and the summary when finished), refreshing with the queue every 3 seconds and hidden before the first run; a **"What the agent read"** panel on the claim page (document and section, in order, from `get_claim_reads`); a "Problem" label for `error` steps and a short note on a claim left for a handler; the instructions page showing the queue instructions and the claim instructions (the full wording is no longer shown). The API client and types change to match. To-do statuses use the brand colors: to do Marigold, in progress Cerulean, done Sea Green, left for a handler Raspberry. **Why now:** the backend and the agent now produce everything the screens need.

Success criteria:

- [x] `npm run check:ts` passes: Prettier, ESLint, `tsc` in strict mode with no `any`, and vitest with at least 80% statement coverage.
- [x] Vitest tests (with `fetch` mocked) check: the queue shows five state counts and filters by the fifth; the run panel shows each to-do item with its status label, the cap, and the summary only when finished; the panel is absent when `get_current_run` returns null; the claim page lists what the agent read, in order, and says nothing was read when the list is empty; an `error` step is labeled "Problem"; a claim left for a handler shows its note and no sign-off panel; the instructions page shows both instruction texts and offers no way to edit them.
- [x] With `npm run dev` running and a run set up through `curl.exe` (start a run with cap 3, write three to-do items, start and decide CLM-1001, fail CLM-1002 twice), the Playwright MCP browser at `http://localhost:5173` shows the run panel with three items. Changing the item statuses through `curl.exe` updates the panel within about 3 seconds without a reload.
- [x] The queue shows CLM-1002 as "Left for a handler" in Raspberry and the tiles read 22 waiting, 0 in progress, 0 waiting for sign-off, 1 decided and 1 left for a handler.
- [x] `#/claims/CLM-1001`, after two reads recorded through `curl.exe`, shows the two sections read, in order, and `#/claims/CLM-1002` shows two Problem steps and the note.
- [x] `#/instructions` shows the queue and claim instructions and no inputs or buttons.
- [x] Screenshots of the queue, a claim and the instructions page in light and dark mode are checked against `docs/BRAND.md`: Instrument Sans for text, JetBrains Mono for ids and amounts, rounded panels with no outlines, no one-sided borders. No console errors.
- [x] Delete `backend/undercover.db` afterwards.

## Phase 6: End-to-end tests, documents and the live run

**Builds:** Playwright tests for the new behavior (driven through the API, so no model is called); the updated `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/STATUS.md` and `backend/README.md`; and the final live run. **Why last:** the tests and the documents describe the finished product.

`docs/SPEC.md`: decisions follow the policy wording and the claims manual (the wording comes first); the queue has five states; the team sees the agent's to-do list for the current run and what it read on each claim; the manual is removed from "Not for now". `docs/TECH_STACK.md`: the agent is a queue agent that hands each claim to a claim agent, with a to-do list, retry middleware and section lookup; the entry points are the queue run and the one-claim run; the backend serves the documents by section. `docs/STATUS.md`: what is built, how to run it (`npm run agent`, `--cap`, named claims), the result of the live run, and what is left out.

Success criteria:

- [x] `npm run e2e` passes with the pilot's tests updated for five states and the new instructions page, and with new tests for: the run panel shows a to-do list written through the API and updates when its statuses change; a run capped at 2 refuses a third claim and the queue shows it still waiting; a claim that fails once shows as waiting again and, after a second failure, as "Left for a handler"; the claim page lists the sections read.
- [x] Running `npm run e2e` twice in a row passes both times, and the development database is untouched.
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/STATUS.md` and `backend/README.md` describe the product as it now is. No emojis.
- [x] **Live run:** stop `npm run dev`, delete `backend/undercover.db`, start `npm run dev`, then `npm run agent -- --cap 5` on the default model. The agent works five claims on its own. Watching the dashboard in the Playwright MCP browser, the to-do list fills in and is ticked off, each claim page shows its steps and the sections read, and the other 20 claims stay `waiting` (checked with `curl.exe` and on the queue page). Each decided claim has one decision and at most one payment; a payout over $1,000 is `awaiting_sign_off` and unpaid. The result goes in `docs/STATUS.md`, including anything the model got wrong, with no further tuning. Delete `backend/undercover.db` afterwards. (Partial result accepted by the student: the run stopped when the watsonx.ai token quota ran out after two claims; see `docs/STATUS.md`.)
- [x] `npm run check` passes in full: ruff format and lint, pyright, pytest with at least 80% coverage, Prettier, ESLint, `tsc`, vitest with at least 80% coverage and Playwright. The output is reported.
- [x] `git status` shows nothing from `data/evals/` or `data/security/` touched or opened, and no thresholds, rules or exclusions were changed to get a pass.

## Open questions

None block the build. These are my defaults, and I will follow them unless you say otherwise.

- **The guard test.** The pilot's test forbids the word `claims_manual` anywhere in `backend/` and `agent/`. This brief makes the manual part of the product, so I narrow the test to allow it in one backend module and add a test that only the two named documents can be served. Evals, security and `knowledge.json` stay forbidden everywhere. I am flagging it because `docs/PROCESS.md` says to stop and ask before changing a rule. If you would rather not change the guard, say so and I will stop at that point in Phase 1.
- **A fifth state.** `left_for_handler` is new in the spec's list of states. The alternative, leaving such a claim `waiting`, would make the next run pick it up again, which the brief does not want.
- **What a handler does with a left-over claim.** The brief says "left for a handler" and nothing more. This build only marks and shows the claim and its reasons. A way for a handler to decide it in the dashboard is a later build.
- **An approved claim whose payment step failed.** If the error comes after a decision of $1,000 or less, the decision stands and the claim stays `decided` with no payment. The report line says "payment pending" and the queue agent is told to name such claims in its summary. It does not pay by itself, and no claim is paid twice.
- **How the agent "finds" a section.** It reads the table of contents from `list_sections` and opens sections by number, as a handler would with an index. I did not add keyword search, because the two documents have 26 sections between them.
- **Small-model risk.** `ibm/granite-4-h-small` has to call `write_todos` and `work_claim` correctly and keep the list honest. If it does not on the live run, the cap and the missed-claims check still hold because they are in the backend. I will report what it got wrong and not tune the prompts, as the pilot did.
- **Token use.** Section lookups cost more tokens than the pilot's one-claim run. The live runs are one claim, then one run of five, each after reseeding.
