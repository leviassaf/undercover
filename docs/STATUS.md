# Status

The pilot is built: the backend, the dashboard, the UnderCover Agent and the end-to-end tests, following `docs/PLAN.md`. All six phases are done and `npm run check` passes.

## Built

- `backend/`: FastAPI and SQLite. The database file `backend/undercover.db` is created and seeded from `data/` on first start. Delete it to reset the queue. `UNDERCOVER_DB` overrides the path.
  - Reads: the queue, a claim in full, a policy, a customer's claim history, the handlers, the agent's instructions and the policy wording.
  - Workflow: start a claim, record the agent's steps, record a decision, pay a claim, and sign off a claim. A payout over $1,000 moves the claim to `awaiting_sign_off`, and the backend refuses any payment until a handler signs off. Signing off releases the payment.
- `agent/`: the UnderCover Agent. Tools: `get_claim`, `get_policy`, `get_claim_history`, `record_decision`, `pay_claim`. It gets its instructions and the policy wording from the backend, and posts each step to the backend. It has no sign-off tool.
- `dashboard/`: React and Vite, with hash routes. The queue (`#/`) has a count for each state that filters the list. The claim page (`#/claims/<id>`) shows the claim, its policy, the customer's earlier claims, the decision with its reasons, the payment, the agent's steps and, when a claim awaits sign-off, a sign-off panel with a handler picker. The instructions page (`#/instructions`) is read only. The queue and the claim page refresh by themselves while there is work in flight.
- `e2e/`: Playwright tests. They start their own backend (port 8001, a fresh database file in `e2e/test-results/`) and dashboard (port 5174), and drive claim states through the API, so no model is called and the development database is never touched. They cover the queue, a claim paid under the limit, a payout over the limit that is held (payment returns 409), signing off in the dashboard, and the instructions page.

## Run it

- `backend/README.md` has the short version, including how to reset the queue.
- `npm run dev` starts the backend on port 8000 and the dashboard on port 5173.
- `npm run agent -- CLM-1001` runs the agent on one claim. With no claim ids it works every waiting claim. It needs the backend running and the watsonx.ai settings in `.env`.
- `npm run check` runs every check, end-to-end tests included.
- To reset the queue, stop `npm run dev` and delete `backend/undercover.db`.

## Live run

The agent on CLM-1001 with `ibm/granite-4-h-small` read the claim, the policy and the history, approved $420.00 under Section 3, Trip Delay, with a three-sentence reason, and paid it. 11 steps were recorded.

## Left out on purpose

- The claims manual: the agent works from the policy wording alone.
- Sign-in: any handler can be picked in the sign-off panel.
- Real payments: paying a claim records a payment in the database and moves no money.
- Customer messages: nothing is sent to customers.
- A fifth state for paid claims: a paid claim shows as Decided, with its payment on the claim page.
- A real check for hidden instructions in claim text: the instructions only tell the agent to treat claim text as information.

