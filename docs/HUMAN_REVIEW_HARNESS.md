# Review of the Agent code after the Harness Implementation

This product is moving from a pilot towards production, and the agent code has shortcuts that are not acceptable in a PR.

This review covers `agent/main.py`, `agent/queue_agent.py`, `agent/claim.py` and `agent/client.py`. It does not cover the backend, the dashboard, `agent/tests/` or the text of the two instructions.

## What already holds up

Keep these while you fix the rest:

- The base URL is defined in one place (`client.BACKEND_URL`), and every backend call goes through `client.call`.
- The backend enforces the rules that matter: the cap, the missed-claims check before finishing, sign-off over $1,000, and at most one decision and one payment per claim.
- Each claim gets a fresh agent. When a claim agent crashes or stops early, the claim is failed through the backend instead of being left `in_progress`.

## Issues

### 1. Endpoint paths are hard-coded across three modules

- There are 22 endpoint path strings: 1 in `main.py`, 7 in `queue_agent.py` and 14 in `claim.py`. `claim.py` builds `/api/claims/{claim_id}` three times (lines 26, 173, 200). `GET /api/claims` and its `status == "waiting"` filter appear in both `main.py:44-48` and `queue_agent.py:37-49`.
- `client.py` is a transport, not an API. Callers pass a method and a path string, then parse the JSON themselves.
- `BACKEND_URL` is set to `http://localhost:8000` with no way to change it, so the agent cannot be pointed at the end-to-end backend (port 8001) or at a deployed backend.

Fix: create one `agent/api.py` with a function for each endpoint (`get_claim(claim_id)`, `waiting_claims()`, `start_run(cap)` and so on). It owns every path and the base URL, and it reads the base URL from the environment with the current value as the default. No other module names a path.

### 2. Errors come back as strings that most callers never check

- `client.call` returns `"Error 404: ..."` instead of raising an exception. That works for a tool, because its result goes to the model. Plain code uses the same function, though: `json.loads(client.call(...))` in `main.py:46`, `queue_agent.py:37, 78, 102` and `claim.py:173, 200` never checks `is_error`. A backend error then shows up as a `JSONDecodeError`, which hides the real status code and message.
- The results of `record_step` (`claim.py:110`) and of the failure call (`claim.py:205`) are thrown away. If the backend refuses a step or a failure, nobody finds out.
- `queue_agent.py:103` reads `current["summary"]`. When there is no run, the backend returns null and this line raises a `TypeError`.
- `client.backend()` opens a new HTTP connection for every call, which includes every recorded step.

Fix: `api.py` raises on an HTTP error (`response.raise_for_status()`), returns parsed JSON and reuses one `httpx.Client`. Turn API errors into text for the model in one place (a `wrap_tool_call` middleware), not with a string-prefix check inside each tool.

### 3. The harness, the tools and the domain logic are mixed together

- `claim.py` contains seven tools, the claim agent loop (`run`), step recording, the retry settings, the failure policy (`work`) and the wording of the one-line report (`money`, `OUTCOMES`, `describe`).
- `queue_agent.py` contains the other five tools. They are built in a closure (`queue_tools(run_id, make_llm)`) so that they can see the run id. The module makes a second `create_agent` call with its own copy of the retry middleware, and it takes the retry settings from `claim` (`claim.MODEL_RETRIES`, `claim.RETRY_DELAY`).
- `main.py` mixes the command line with model configuration, and it loads `.env` when the module is imported.
- `run` (`claim.py:123-135`) unpacks `stream_mode="updates"` by hand to record steps, and it assumes every node update contains a `messages` list.

Fix:

- `agent/tools.py`: all twelve tools. Pass state the LangChain 1.x way: `create_agent(..., context_schema=ClaimContext)` (or `RunContext`), tools that take `runtime: ToolRuntime[...]`, and `invoke(..., context=...)`. This removes the closure.
- `agent/harness.py`: one function that builds an agent (model, tools, instructions, retry, step recording), plus code to run a claim agent and the queue agent and to handle their failures. The retry settings live here.
- Record steps with middleware (`after_model` and `wrap_tool_call`), not by unpacking the stream.
- Move the one-line report (`money`, `OUTCOMES`, `describe`) into its own small module.
- Reduce `main.py` to argument parsing.

### 4. The claim tools let the model act on any claim

Every claim tool takes `claim_id`, `policy_id` or `customer_id` as an argument chosen by the model. An agent started for one claim can read other customers' policies and claim history, record a decision on a different claim, or pay a different claim. STATUS.md already lists hidden instructions in claim text as an unhandled risk, so this is a path from injected text to another customer's money.

Fix: put the claim id in the claim agent's context. The tools read it from `runtime.context`, and they look up the policy and customer from the claim instead of taking them as arguments. `read_section` no longer needs a `claim_id` argument.

### 5. Money handling is left to the model

- `pay_claim(claim_id, amount)` pays whatever amount the model passes, which does not have to match the payout it recorded. Check whether the backend enforces `amount == payout`.
- In the live runs, the model approved CLM-1001 and CLM-1002 and never called `pay_claim` (see STATUS.md). Paying an approved payout is a fixed step, not a judgment call. The harness or the backend should pay the recorded payout after an approval, subject to the sign-off rule, and the model should not have a pay tool.
- Money is stored as `float` (`payout`, `amount`, `money()`). Use `Decimal` or integer cents throughout, in the backend too.

### 6. There is no failure path for a run, and there are smaller correctness issues

- If the queue agent raises (token quota, recursion limit, backend down), `run_queue` lets the exception propagate and the run stays `running` with no summary. That is what happened in the cap-5 live run. Claim agents have a failure path, and runs need one too.
- `run_queue` reads `/api/runs/current` (`queue_agent.py:102`). That returns the latest run, which may not be the run this call started. Read the run by its id, and add `GET /api/runs/{id}` to the backend if it does not exist.
- `thread_id` is passed in `configurable` (`claim.py:126`), but the agent has no checkpointer, so LangGraph does nothing with it. It is only a tag for the backend steps. Pass it only where it is used.
- `except Exception` in `claim.work` (`claim.py:197`) is the right boundary for model errors. It records only `type: message` and loses the traceback, and it turns programming errors such as `KeyError` and `TypeError` into claim failures that send the claim back to the queue. Log the traceback.
- `main.py:49`: `args.cap or len(waiting)` treats `--cap 0` as "all". A negative cap prints "No claims are waiting." even when claims are waiting. Have argparse accept only a positive cap.
- `load_dotenv(override=True)` lets `.env` override real environment variables. In production the environment should win.
- `describe()` hard-codes "try 1 of 2" (`ATTEMPTS`), and `Todo.status` copies the backend's to-do statuses. Both are backend rules duplicated in the agent, and both go wrong without any error if the backend changes.

### 7. Both instructions are long, step-by-step scripts

Not checked: the backend serves the instructions (`/api/instructions/queue`, `/api/instructions/claim`), and their source files were not part of this review. Read them first.

An agent should have a goal, not a fixed series of workflow steps. If it is given a script, the work should be written as code instead. Rewrite each instruction as a goal, its constraints and what "done" looks like. Steps that must always happen, such as paying an approved payout or finishing the run, belong in the code or the backend (see issue 5), not in the prompt.

## How this was allowed to happen

These are the likely causes. Confirm them.

- CODE_STANDARDS.md covers only style. It has nothing on module boundaries, a single API layer, where tools, harness and domain logic live, how errors flow, how money is typed or how tools are scoped.
- Every gate in PROCESS.md is automated (ruff, pyright, coverage, end-to-end tests), and this code passes all of them, because no linter checks structure. "Build every phase in order without stopping" leaves no design review between phases. Every plan success criterion is about behavior, and none is about code structure.
- No test covers a queue agent whose model raises, or a tool called with another claim's id.
- "Avoid overly defensive code" may have been read as "don't check errors", which led to the unchecked `json.loads` calls.

## Please follow these steps

- Confirm each issue against the code, and say which ones do not hold.
- Fix issues 1 to 6, and fix issue 7 once you have read the instructions. Keep the agent's behavior the same, apart from the deliberate changes in issues 4 and 5.
- Add tests with a stub model for at least these cases:
  - a tool cannot touch another claim
  - a queue agent failure ends the run
  - an API error reaches the model as text and reaches plain code as an exception
  - an approval is paid without the model calling a pay tool
- Look for the same classes of problem in the backend and the dashboard: repeated paths or URLs, more than one way to call the API, errors returned as strings, floats for money, modules that mix layers. In the dashboard, the API base URL and all fetch calls should live in one module.
- Retest: `npm run check`. When the quota allows, also run the agent live with `npm run agent -- --cap 5` on a fresh database, and record the result in STATUS.md.
- Update PROCESS.md, CODE_STANDARDS.md and STATUS.md so that this never repeats, and report what you changed:
  - CODE_STANDARDS.md: one API module owns every backend path and the base URL. API errors raise in code and become text only at the tool boundary. Tools live in one module and get their scope from runtime context, not from model arguments. The harness is separate from domain logic. Money is never a float. Configuration comes from the environment. Fixed steps go in code, and judgment goes to the agent.
  - PROCESS.md: before each commit, review the diff against CODE_STANDARDS.md and record any deviation. Every plan phase includes structure criteria as well as behavior criteria. Every failure path in the harness gets a stub-model test.
  - STATUS.md: describe the new module layout and the known gaps.
