# Status

The pilot is being built in phases, following `docs/PLAN.md`.

## Built

- `backend/`: FastAPI and SQLite. The database file `backend/undercover.db` is created and seeded from `data/` on first start. Delete it to reset the queue. `UNDERCOVER_DB` overrides the path.
  - Reads: the queue, a claim in full, a policy, a customer's claim history, the handlers, the agent's instructions and the policy wording.
  - Workflow: start a claim, record the agent's steps, record a decision, pay a claim, and sign off a claim. A payout over $1,000 moves the claim to `awaiting_sign_off`, and the backend refuses any payment until a handler signs off. Signing off releases the payment.
- `agent/`: the UnderCover Agent. Tools: `get_claim`, `get_policy`, `get_claim_history`, `record_decision`, `pay_claim`. It gets its instructions and the policy wording from the backend, and posts each step to the backend. It has no sign-off tool.
- `dashboard/`: React and Vite, with hash routes. The queue (`#/`) has a count for each state that filters the list. The claim page (`#/claims/<id>`) shows the claim, its policy, the customer's earlier claims, the decision with its reasons, the payment, the agent's steps and, when a claim awaits sign-off, a sign-off panel with a handler picker. The instructions page (`#/instructions`) is read only. The queue and the claim page refresh by themselves while there is work in flight.
- `e2e/`: still the hello-world skeleton.

## Run it

- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173.
- `npm run agent -- CLM-1001` runs the agent on one claim. With no claim ids it works every waiting claim. It needs the backend running and the watsonx.ai settings in `.env`.
- `npm run check` runs every check.

## Live run

The agent on CLM-1001 with `ibm/granite-4-h-small` read the claim, the policy and the history, approved $420.00 under Section 3, Trip Delay, with a three-sentence reason, and paid it. 11 steps were recorded.
