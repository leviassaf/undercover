# Status

The pilot is built (backend, dashboard, agent, end-to-end tests), and so is the harness build from `docs/PLAN_HARNESS.md` (backend, agents, dashboard, end-to-end tests, documents). The agent code was then restructured after the review in `docs/HUMAN_REVIEW_HARNESS.md` (see "After the review"). The model then moved from watsonx.ai to OpenRouter, because the watsonx.ai quota ran out (see "The model" and `docs/PLAN_OPENROUTER.md`). The full live run of five claims has now completed on OpenRouter (see "Live runs so far").

## Built

- `backend/`: FastAPI and SQLite. The database file `backend/undercover.db` is created and seeded from `data/` on first start. Delete it to reset the queue. `UNDERCOVER_DB` overrides the path.
  - Money is a `Decimal` in code and whole cents in the database (`payout_cents`, `amount_cents`, see `backend/money.py`). On the wire it is still a number with two decimals. A database made before this change has the old columns: delete `backend/undercover.db` to reseed.
  - Reads: the queue, a claim in full, a policy, a customer's claim history, the handlers and the two instruction files (`/api/instructions/queue` and `/api/instructions/claim`).
  - Documents: `GET /api/documents` lists the sections of the policy wording and the claims manual. `POST /api/claims/{id}/reads` returns one section and records that it was read. `GET /api/claims/{id}/reads` lists what was read, oldest first. Only these two documents can be read.
  - Workflow: start a claim, record the agent's steps, record a decision, pay a claim, and sign off a claim. A payout over $1,000 moves the claim to `awaiting_sign_off`, and the backend refuses any payment until a handler signs off.
  - Runs: `POST /api/runs` starts a run with a cap (a new run stops the old one and fails its in-progress claims). `GET /api/runs/{id}` returns one run. `PUT /api/runs/{id}/todos` replaces the to-do list. `POST /api/runs/{id}/claims` starts a claim and refuses a claim beyond the cap. `GET /api/runs/{id}/missed` lists what the run has missed. `POST /api/runs/{id}/finish` refuses to finish while a claim is missed. `POST /api/runs/{id}/failure` ends a running run as `failed` and keeps the reason as its summary. `GET /api/runs/current` returns the latest run, or null.
  - Failures: `POST /api/claims/{id}/failure` records a failure, writes a `error` step and sends the claim back to `waiting`. A second failure moves it to the fifth state, `left_for_handler`.
- `agent/`: two agents on one model, in six modules.
  - `agent/api.py`: the only module that names a backend path or the base URL (`UNDERCOVER_API_URL`, default `http://localhost:8000`). One function per endpoint, one shared `httpx.Client`, and it raises `ApiError` on an HTTP error.
  - `agent/tools.py`: all eleven tools. The claim agent's tools (`get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `record_decision`) take their claim from `ClaimContext` in `runtime.context`, so none takes a claim, policy or customer id from the model. The queue agent's tools (`write_todos`, `list_waiting_claims`, `work_claim`, `check_queue`, `finish_run`) take the run from `RunContext`. Nobody has a pay or sign-off tool.
  - `agent/harness.py`: `build_agent` (retry, step recording, tool errors as text), `work_claim` (start, run a fresh claim agent, fail the claim if still in progress, pay an approved payout that is clear to pay) and `run_queue` (a run that ends without finishing is marked `failed` with the reason). Steps are recorded by middleware, and the retry settings live here.
  - `agent/report.py`: the one-line report of a claim. `agent/llm.py`: the OpenRouter model. `agent/main.py`: argument parsing only; `--cap` must be at least 1, and `.env` is loaded without overriding the environment.
  - The queue agent starts a run, writes the to-do list, picks the order and hands each claim to a claim agent through `work_claim`. It finishes with a summary, and the backend refuses to finish while a claim within the cap is missed. The claim agent is fresh for each claim and reads the sections it needs, not whole documents. A model error is retried twice, then the claim is failed through the backend.
- `dashboard/`: React and Vite, with hash routes. All backend calls and the `/api` base live in `dashboard/src/api.ts`. The queue (`#/`) shows the current run (its cap, each to-do item and, when finished, the summary, or the reason when the run failed) above five state counts that filter the list. The claim page (`#/claims/<id>`) shows the claim, its policy, the customer's earlier claims, the decision, the payment, the agent's steps (a failure is labelled "Problem"), the sections the agent read, a note for a claim left for a handler and, when a claim awaits sign-off, a sign-off panel. The instructions page (`#/instructions`) is read only and shows both agents' instructions. The pages refresh by themselves while there is work in flight.
- `e2e/`: Playwright tests. They start their own backend (port 8001) and dashboard (port 5174) and call no model. They cover the five states, the instructions page, the run panel, the cap of 2, a claim that fails once and then twice, and the sections read.

## Run it

- `backend/README.md` has the short version, including how to reset the queue.
- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173.
- `npm run agent -- --cap 5` runs the queue agent, which works at most five claims. `npm run agent -- CLM-1001 CLM-1002` works the named claims (the named claims win over `--cap`). It needs the backend running and `OPENROUTER_API_KEY` in `.env`. Set `UNDERCOVER_API_URL` to point it at another backend, such as `http://127.0.0.1:8001`.
- `npm run check` runs every check, end-to-end tests included.
- To reset the queue, stop `npm run dev` and delete `backend/undercover.db`.
- Do not start a queue run while a single claim is being worked with `npm run agent -- CLM-...`. A new run fails every claim that is in progress, including that one, so the single-claim run would be left with a claim it is still working.

## The model

The agent ran on watsonx.ai (`ibm/granite-4-h-small`) until the Lite plan's monthly token quota ran out. It now runs on OpenRouter through `ChatOpenAI` (`agent/llm.py`, plan in `docs/PLAN_OPENROUTER.md`):

- The default is `deepseek/deepseek-v4.1-flash` with `reasoning_effort="low"`. `MODEL_NAME` overrides it and is used exactly as written. The old `watsonx/` prefix is no longer stripped.
- The only setting is `OPENROUTER_API_KEY`. The client does not retry (`max_retries=0`) and times out after 120 seconds, so `ModelRetryMiddleware` in the harness is the only retry layer. That middleware retries every error, so a wrong key (401) or an empty balance (402) is tried three times before the claim or run fails with the reason.
- Course files that still describe watsonx.ai and were left alone: `AGENTS.md`, `setup/INSTRUCTIONS.md`, `setup/setup.ipynb` and `labs/week1day4.ipynb`. The watsonx.ai packages (`langchain-ibm`, `ibm-watsonx-ai`) stay in `pyproject.toml` because the two notebooks import them. The product does not use them.
- The live runs below that name `ibm/granite-4-h-small` were on the earlier model. They are kept because they show the run failure path working.

## After the review

`docs/HUMAN_REVIEW_HARNESS.md` found structure problems in the agent code. Each issue held against the code, and all are fixed:

- Issue 1: `agent/api.py` owns the 22 paths and the base URL, which `UNDERCOVER_API_URL` can change. The old `agent/client.py`, `agent/claim.py` and `agent/queue_agent.py` are gone.
- Issue 2: `agent/api.py` raises `ApiError` and reuses one `httpx.Client`. A `wrap_tool_call` middleware turns an API error into text for the model, and nothing else checks for an error string. Steps and failures are no longer thrown away: a refused step or failure raises.
- Issue 3: tools, harness, report, model and command line are separate modules, steps are recorded by `after_model` and `wrap_tool_call` middleware, and the closure is replaced by `context_schema` with `ToolRuntime`.
- Issue 4: a claim agent's tools take the claim from its context and look up the policy and customer from it.
- Issue 5: the backend already enforced `amount == payout`, so a model could not pay a wrong amount. The model no longer has a pay tool, and `work_claim` in the harness pays the recorded payout of an approved claim that is clear to pay. Money is `Decimal` in the agent and whole cents in the backend.
- Issue 6: a run whose queue agent raises or stops without finishing is marked `failed` with the reason (`POST /api/runs/{id}/failure`) and the dashboard shows it. The run is read by its id (`GET /api/runs/{id}`). `thread_id` is only a tag on steps. The traceback of a failed claim or run is logged. `--cap` must be at least 1. `.env` no longer overrides the environment. The "try 1 of 2" wording is gone from the report, and the agent keeps no copy of the backend's to-do statuses in its report code.
- Issue 7: both instructions are rewritten as a goal, what the agent can do and what done looks like. Paying is no longer in them. The queue instruction no longer scripts the order of steps.

The backend and dashboard were checked for the same classes of problem. Money was a float in the backend and is fixed. The dashboard already kept every `fetch` in `dashboard/src/api.ts`, and the `/api` base is now one constant there. No module in the backend or dashboard returns errors as strings.

## Known gaps

- The to-do status is a plain string in `agent/tools.py`, so the backend, which owns the list of statuses, is the one that refuses a bad one. The model sees that refusal as text, and the instruction names the four statuses.
- The live runs after the restructure were on one model, `deepseek/deepseek-v4.1-flash`, and one set of five claims. They check that the harness works, not how accurate the decisions are. Accuracy is for the evaluations in a later build.
- Instructions were rewritten as goals and not tuned. The one live run of five claims followed them, but one run is not a trial of other models.
- The dashboard types money as a `number`. It only displays amounts and does no arithmetic on them.
- Claim amounts (`amount_claimed`, item amounts, `trip_cost`, `amount_paid`) stay JSON numbers inside the seeded rows and become `Decimal` only when the backend sends them. Decisions and payments, the money the agent moves, are stored in cents.
- The report line no longer says which try failed, so the queue agent sees only `back in the queue` or `left for a handler`.
- More than the cap could start at once in `POST /api/runs/{id}/claims`. Before the fix, six simultaneous starts with a cap of 2 let more than two claims in. The queue agent's tool calls from one model turn run in parallel (LangGraph's `ToolNode` uses an executor), so this could happen live. The cap check is now one statement, and `test_simultaneous_starts_cannot_pass_the_cap` covers it in `npm run check`. No live run has shown it.
- Two simultaneous starts of the same waiting claim can both succeed, so two agents could work one claim. This predates the cap fix. The waiting check runs outside the write, so a fix would make the status change conditional on `status = 'waiting'`.

## Live runs so far

- **After the move to OpenRouter, `deepseek/deepseek-v4.1-flash`, no tuning.** The first call was accepted with `max_completion_tokens` and `reasoning_effort="low"`, so neither needed to be dropped.
  - `--cap 1` on a fresh database: CLM-1001 was approved at $420.00 with a reason of three sentences and the figures right, with policy section "Section 3, Trip Delay". It was paid once, by the harness, for the recorded amount. The claim agent read 12 sections (wording 3, 1, 9, 10 and 12, manual 4 to 10) in 38 steps. The to-do list had one item, the run was `finished` with a summary, and the other 24 claims stayed `waiting`. It cost about $0.0015.
  - `--cap 5` on a fresh database: the run finished in about two minutes and cost about $0.017. The queue agent chose the five largest claims. CLM-1003 was approved at $3,750.00 and CLM-1008 at $2,240.00, and both are `awaiting_sign_off` and unpaid, as the rule for a payout over $1,000.00 requires. CLM-1012, CLM-1015 and CLM-1016 were declined, each with a policy section. All five to-do items were `done`. No claim was paid, each claim has one decision, no step is an error, and the other 20 claims stayed `waiting`. The summary matches the backend: the same decisions and payouts, and it names the two claims that need sign-off. The run ended through `finish_run` after the missed-claims check.
  - Not checked: whether the decisions are right. The answer key in `data/evals/` was not opened.
  - Cost: the key's usage went from $0.5344 to $0.5525 over the two runs, about $0.018 in all.
- The runs below are from the earlier model, `ibm/granite-4-h-small` on watsonx.ai.
- After the restructure, `npm run agent -- --cap 5` on a fresh database could not run: the first model call was refused with `token_quota_reached` (HTTP 403). The run was marked `failed` with that reason, the dashboard shows it, and all 25 claims stayed `waiting`. This is the first live check of the run failure path. The quota resets next month. The five-claim run was then done on OpenRouter (above).
- Claim agent on CLM-1001 with `ibm/granite-4-h-small`: it read sections 3 and 10 of the wording and sections 4 and 6 of the manual, and recorded an approval of $420.00. It never called `pay_claim`, so the report said payment pending. No tuning was done.
- Queue agent with `--cap 1`: it wrote a to-do list covering all 25 claims, not only the one it would work, and worked exactly one claim (CLM-1001). The other 24 stayed `waiting` in the backend. Its summary said the claim was paid although the earlier run on the same claim had not paid it. No tuning was done.
- Queue agent with `--cap 5` on a fresh database, `ibm/granite-4-h-small`: **incomplete.** The watsonx.ai Lite plan's monthly token quota ran out (`token_quota_reached`, HTTP 403) about four minutes in, so the run did not finish. No tuning was done and the run was not repeated. What happened before that:
  - The to-do list had five items (CLM-1001 to CLM-1005), as the cap allows. At the end, CLM-1001 was `done`, CLM-1002 and CLM-1003 were `in_progress`, and the other two were `todo`.
  - CLM-1001 was approved at $420.00 and paid once, after reads of wording sections 3, 9 and 10.
  - CLM-1002 was approved at $750.00 but never paid (the model did not call `pay_claim`, as in the first live run). Its reason has the figures wrong: it works out $580 in the text and records $750. Reads: wording 5, manual 4 and 6.
  - CLM-1003 read wording section 7, then the quota error hit. The claim went back to `waiting` with an `error` step, which is the designed behavior. CLM-1004 and CLM-1005 were never started.
  - The run stayed `running` with no summary, so the missed-claims check, `finish_run` and the summary were not exercised live. The other 22 claims stayed `waiting`, and no claim has more than one decision or one payment. No payout was over $1,000.
  - The quota resets next month. To redo the run: stop `npm run dev`, delete `backend/undercover.db`, start `npm run dev`, and run `npm run agent -- --cap 5`.

## Left out on purpose

- A handler cannot decide a claim left for a handler in the dashboard yet. It shows a note.
- Sign-in: any handler can be picked in the sign-off panel.
- Real payments: paying a claim records a payment in the database and moves no money.
- Customer messages: nothing is sent to customers.
- A real check for hidden instructions in claim text: the instructions only tell the agent to treat claim text as information.
