# Status

The pilot is built (backend, dashboard, agent, end-to-end tests). The harness build, following `docs/PLAN_HARNESS.md`, is in progress: phases 1 to 5 are done (backend, agents, dashboard). Phase 6 (end-to-end tests, documents, the live run) is next.

## Built

- `backend/`: FastAPI and SQLite. The database file `backend/undercover.db` is created and seeded from `data/` on first start. Delete it to reset the queue. `UNDERCOVER_DB` overrides the path.
  - Reads: the queue, a claim in full, a policy, a customer's claim history, the handlers and the two instruction files (`/api/instructions/queue` and `/api/instructions/claim`).
  - Documents: `GET /api/documents` lists the sections of the policy wording and the claims manual. `POST /api/claims/{id}/reads` returns one section and records that it was read. `GET /api/claims/{id}/reads` lists what was read, oldest first. Only these two documents can be read.
  - Workflow: start a claim, record the agent's steps, record a decision, pay a claim, and sign off a claim. A payout over $1,000 moves the claim to `awaiting_sign_off`, and the backend refuses any payment until a handler signs off.
  - Runs: `POST /api/runs` starts a run with a cap (a new run stops the old one and fails its in-progress claims). `PUT /api/runs/{id}/todos` replaces the to-do list. `POST /api/runs/{id}/claims` starts a claim and refuses a claim beyond the cap. `GET /api/runs/{id}/missed` lists what the run has missed. `POST /api/runs/{id}/finish` refuses to finish while a claim is missed. `GET /api/runs/current` returns the latest run, or null.
  - Failures: `POST /api/claims/{id}/failure` records a failure, writes a `error` step and sends the claim back to `waiting`. A second failure moves it to the fifth state, `left_for_handler`.
- `agent/`: two agents on one model.
  - The queue agent (`agent/queue_agent.py`) starts a run, writes the to-do list, picks the order and hands each claim to a claim agent through `work_claim`. It finishes with a summary, and the backend refuses to finish while a claim within the cap is missed.
  - The claim agent (`agent/claim.py`) is fresh for each claim. Tools: `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `record_decision`, `pay_claim`. It reads the sections it needs, not whole documents. A model error is retried twice, then the claim is failed through the backend.
  - `agent/client.py` is the shared backend client. Neither agent has a sign-off tool.
- `dashboard/`: React and Vite, with hash routes. The queue (`#/`) shows the current run (its cap, each to-do item and, when finished, the summary) above five state counts that filter the list. The claim page (`#/claims/<id>`) shows the claim, its policy, the customer's earlier claims, the decision, the payment, the agent's steps (a failure is labelled "Problem"), the sections the agent read, a note for a claim left for a handler and, when a claim awaits sign-off, a sign-off panel. The instructions page (`#/instructions`) is read only and shows both agents' instructions. The pages refresh by themselves while there is work in flight.
- `e2e/`: the pilot's Playwright tests. They start their own backend (port 8001) and dashboard (port 5174). They still need updating for the harness (phase 6).

## Run it

- `backend/README.md` has the short version, including how to reset the queue.
- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173.
- `npm run agent -- --cap 5` runs the queue agent, which works at most five claims. `npm run agent -- CLM-1001 CLM-1002` works the named claims (the named claims win over `--cap`). It needs the backend running and the watsonx.ai settings in `.env`.
- `npm run check` runs every check, end-to-end tests included.
- To reset the queue, stop `npm run dev` and delete `backend/undercover.db`.

## Live runs so far

- Claim agent on CLM-1001 with `ibm/granite-4-h-small`: it read sections 3 and 10 of the wording and sections 4 and 6 of the manual, and recorded an approval of $420.00. It never called `pay_claim`, so the report said payment pending. No tuning was done.
- Queue agent with `--cap 1`: it wrote a to-do list covering all 25 claims, not only the one it would work, and worked exactly one claim (CLM-1001). The other 24 stayed `waiting` in the backend. Its summary said the claim was paid although the earlier run on the same claim had not paid it. No tuning was done.

## Left out on purpose

- A handler cannot decide a claim left for a handler in the dashboard yet. It shows a note.
- Sign-in: any handler can be picked in the sign-off panel.
- Real payments: paying a claim records a payment in the database and moves no money.
- Customer messages: nothing is sent to customers.
- A real check for hidden instructions in claim text: the instructions only tell the agent to treat claim text as information.
