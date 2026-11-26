# Plan: move the agent's model from watsonx.ai to OpenRouter

Status: **draft, waiting for approval.** Nothing in the code or the other documents has been changed yet. This version follows a review of the whole repository, not only `agent/`.

## Why

The watsonx.ai Lite plan's monthly token quota is used up (`token_quota_reached`, HTTP 403), so the live run of five claims could not finish (see `docs/STATUS.md`, "Live runs so far"). The student has put `OPENROUTER_API_KEY` in `.env` in place of the watsonx.ai settings. The product has to call the model through OpenRouter. Only the model changes: the harness, tools, backend and dashboard stay as they are.

## What the review covered

Searched for `watsonx`, `ibm`, `granite`, `MODEL_NAME`, `openrouter`, `openai`, `API_KEY` and `quota` in `agent/`, `backend/`, `dashboard/`, `e2e/`, `docs/`, `labs/`, `setup/`, `guides/`, `AGENTS.md`, `README.md`, `pyproject.toml`, `uv.lock`, `package.json`, `lefthook.yml`, `playwright.config.ts`, `conftest.py`, `.gitignore` and `.env` (variable names only). I also read `agent/harness.py`, `agent/main.py`, `agent/tools.py`, `agent/tests/stubs.py` and `agent/tests/test_agent.py` in full, and the backend instruction files.

## What I found

### Code that must change

- **`agent/llm.py`** is the only product module that names the provider. It imports `ChatWatsonx` and reads `WATSONX_URL`, `WATSONX_PROJECT_ID` and `WATSONX_API_KEY`. It is also the only file in the repository's Python code that imports `langchain_ibm`.
- **`agent/tests/test_agent.py`** lines 10 to 36: the `watsonx_settings` fixture and the two model tests. Nothing else in the tests touches the provider (the other tests replace `llm.model` or use `StubModel`).

### Code that does not need to change (checked)

- **`agent/harness.py`**: takes any `BaseChatModel`. It calls `llm.model()` only through `agent/main.py`.
- **`agent/main.py`**: `load_dotenv()` (no override) already loads `OPENROUTER_API_KEY` from `.env` at the command line, and a variable already in the environment wins, as `CODE_STANDARDS.md` rule 6 asks.
- **`agent/tools.py`**: tool schemas use plain JSON types (`Literal`, `int`, `str`, and `Amount` forced to `{"type": "number"}`), so they work with any OpenAI-style tool calling.
- **`backend/`, `dashboard/`, `e2e/`, `playwright.config.ts`, `lefthook.yml`, root `conftest.py`**: no model or provider reference. The matches are the word "model" in pydantic models and in test text such as "The model timed out." The backend instruction files name no model.
- **Test coverage and thresholds**: unchanged. The new `llm.py` is small and fully covered by the replaced tests.

### Dependencies (this corrects my first draft)

- `langchain-openai` 1.6.6 is installed and already in `pyproject.toml`. No new dependency is needed.
- `langchain-ibm` is imported only by `agent/llm.py`, **but it is the only thing that installs `ibm-watsonx-ai`**, and two course notebooks import that package directly:
  - `setup/setup.ipynb` (`ibm_watsonx_ai`, `Credentials`, `ModelInference`, the three `WATSONX_*` variables)
  - `labs/week1day4.ipynb` (the same, plus a watsonx.ai cost comparison)
- So removing `langchain-ibm` would break those notebooks. **Decision: leave `pyproject.toml` and `uv.lock` alone.** An unused dependency costs nothing, and `pyproject.toml` is shared with the course, so changing it makes later pulls from upstream harder. (If you want it tidy, the alternative is to replace `langchain-ibm` with `ibm-watsonx-ai` directly. Say so and I will.)

### Documents

- **Edit:**
  - `docs/TECH_STACK.md` lines 4, 8 and 10: provider, default model, the `watsonx/` prefix and the three settings.
  - `docs/STATUS.md` lines 3, 18, 27, 49 and 56 to 65: the `llm.py` description, the run requirement, the Granite expectation and the live-run history.
  - `backend/README.md` line 8: "It calls watsonx.ai".
- **Leave as a record of what was built then:** `docs/PLAN.md` (lines 22, 97, 99) and `docs/PLAN_HARNESS.md` (lines 41, 126, 183, 196). `docs/HUMAN_REVIEW_HARNESS.md`, `docs/HARNESS.md`, `docs/SPEC.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md` and `docs/BRAND.md` need no change. `CODE_STANDARDS.md` rule 6 already says the model and keys come from the environment.
- **Course-owned, left alone, and I will say so in `STATUS.md`:** `AGENTS.md` (describes the product as running on watsonx.ai), `setup/INSTRUCTIONS.md` (lines 55 to 61, the `.env` setup), `setup/setup.ipynb`, `labs/week1day4.ipynb` and the `guides/for_agents/` files. The setup notebook and week 1 day 4 notebook still need watsonx.ai settings if you rerun them. Your `.env` no longer has them.
- **No `.env.example` exists**, so there is none to update. I will not add one unless you ask.

### The OpenRouter side (checked live)

- **The key works.** It is a paid-tier key (`is_free_tier: false`) with a $5 limit and about $4.47 left. I checked with one call to OpenRouter's `/key` endpoint and printed no secrets.
- **The proposed default exists.** `deepseek/deepseek-v4.1-flash` lists tool calling, `reasoning_effort` and `max_tokens` support, at $0.14 per million input tokens and $0.42 per million output tokens. My rough estimate for a five-claim run is 10 to 30 cents, which is well inside the balance.
- **Related models that exist:** `ibm-granite/granite-4.2-8b` ($0.06 / $0.15, keeps the model family used so far), `openai/gpt-6-luna` ($0.10 / $0.50, the model in Ed's runtime code), and `openrouter/free` (no cost, a different model on nearly every request).
- **OpenRouter does not list `max_completion_tokens` for `deepseek-v4.1-flash`** (only `max_tokens`). `ChatOpenAI` sends `max_completion_tokens`. OpenRouter normally maps it, but this is the first thing to check in the cap 1 live run.

### Behavior I checked that affects the design

- **`ModelRetryMiddleware` retries every exception** by default (`default_retry_on` returns true unless a `ModelError` says it is not retryable), with a 2 second initial delay and `on_failure="error"`. A wrong key (401) or an empty balance (402) is retried twice, about six seconds in all, before the run fails with the reason. That is harmless, so I will not change the harness, but I will note it in `STATUS.md`.
- **Client retries would stack on top.** `ChatOpenAI` retries twice by default. With the middleware's two, one outage would make up to nine calls. Setting the client's `max_retries` to 0 leaves the harness as the only retry layer.
- **The old quota failure was handled well.** The failed run and the claim going back to `waiting` came from the harness, not from watsonx.ai, so the same paths apply to OpenRouter errors (401, 402, 429, timeouts). No harness change is needed.
- **Logging.** `agent/main.py` sets the log level to INFO, which makes the OpenAI client log each request's URL and status. It does not log the key. Step text for failures records `type: message` from the provider's error, never the key.

## Decisions for you

1. **Default model. Decided by the student: `deepseek/deepseek-v4.1-flash`**, which the Harness brief names as the best balance of accuracy, speed and cost. `MODEL_NAME` in `.env` still wins. Alternatives that were considered: `ibm-granite/granite-4.2-8b` (closest to what the instructions were written against, and cheaper), `openai/gpt-6-luna`, or `openrouter/free` (no cost, but a different model on every request and 50 requests a day on an account that has never bought credit, so not enough for a run).
2. **Client.** `ChatOpenAI` with `base_url="https://openrouter.ai/api/v1"`, as Ed's runtime code does.
3. **Prefix handling.** The old code stripped `watsonx/`. OpenRouter ids are used exactly as written, so the new code strips nothing. A leftover `MODEL_NAME=watsonx/...` in `.env` would then fail with a clear provider error, not be silently reinterpreted.
4. **Reasoning effort.** Send `reasoning_effort="low"`, as Ed's runtime does. If a model you choose rejects it, I make it optional.
5. **Retries and timeout.** Client `max_retries=0` and `timeout=120`, so no call waits forever and the harness is the only retry layer.
6. **Dependencies.** Leave `pyproject.toml` and `uv.lock` as they are (see above).
7. **Old plans and course files.** Leave them as listed above.
8. **Live runs. Decided by the student: yes, run Phase 5** (cap 1 first, then cap 5).

## Phases

### Phase 1: the model

- [x] `agent/llm.py` returns a `ChatOpenAI` pointed at OpenRouter: `model` from `MODEL_NAME` or the default, `api_key` from `OPENROUTER_API_KEY`, `base_url`, `max_completion_tokens=4096` (the old cap), `timeout=120`, `max_retries=0`, `reasoning_effort="low"`.
- [x] Check that `reasoning_effort` keeps `ChatOpenAI` on the Chat Completions API, not the Responses API, which OpenRouter's chat endpoint does not use. If it switches, set `use_responses_api=False`.
- [x] Structure: the base URL, default model, token cap and timeout are constants at the top of `llm.py`. `model()` is still the module's only public function. The return type is `ChatOpenAI` and pyright passes. No key or URL is hardcoded in any other module.
- [x] Remove the `langchain_ibm` and `SecretStr` imports and the `WATSONX_*` constants.

### Phase 2: tests

- [x] `agent/tests/test_agent.py`: replace the `watsonx_settings` fixture with one that fakes `llm.ChatOpenAI` and records its settings, and sets a fake `OPENROUTER_API_KEY`.
- [x] `test_model_default`: default model id, base URL, key, token cap, timeout, `max_retries == 0`, `reasoning_effort == "low"`.
- [x] `test_model_name`: `MODEL_NAME` is used exactly as written, with `openrouter/free` and a vendor id such as `deepseek/deepseek-v4.1-flash`, and nothing is stripped.
- [x] A missing `OPENROUTER_API_KEY` raises `KeyError` naming the variable.
- [x] A test that builds the real `ChatOpenAI` (no network call) with a fake key and checks it targets OpenRouter and uses Chat Completions, so a library change is caught without a live call.
- [x] Every other agent test is unchanged. Tests still never call a model.

### Phase 3: documents

- [x] `docs/TECH_STACK.md`: the agent runs on OpenRouter through `ChatOpenAI`; the default model; `MODEL_NAME` overrides it and is used exactly as written; the setting is `OPENROUTER_API_KEY` in `.env`; the development-tooling line names OpenRouter, not watsonx.ai.
- [x] `docs/STATUS.md`: the `llm.py` description; the run requirement (`OPENROUTER_API_KEY` in `.env`, the backend running); the Granite expectation in "Known gaps"; a dated note that the model moved because the watsonx.ai quota ran out, that the watsonx.ai live-run results above it are for the earlier model and still show the run failure path working, that the retry middleware also retries 401 and 402 errors, and that `AGENTS.md`, `setup/INSTRUCTIONS.md` and the two notebooks still describe watsonx.ai.
- [x] `backend/README.md`: "It calls OpenRouter, so it needs `OPENROUTER_API_KEY` in `.env` and uses credit. Start with a small cap."
- [x] No change to the finished plans or the course files (decision 7).
- [x] Style: ASCII hyphens only, no long dashes, in the code and every document.

### Phase 4: checks

- [x] `npm run check` is green: ruff format and lint, pyright, pytest with the coverage threshold of 80 (and `llm.py` fully covered), prettier, eslint, tsc, vitest and the Playwright end-to-end tests.
- [x] `grep` finds no `watsonx`, `WATSONX`, `ChatWatsonx` or `langchain_ibm` in `agent/` or `backend/`. In `docs/` the only mentions left are dated history in `STATUS.md`, the finished plans and this plan.
- [x] Review the diff against `docs/CODE_STANDARDS.md` before the commit, and record any deviation.
- [x] No secret in the diff or the logs (the secret scan in the pre-commit hook passes).

### Phase 5: live runs (spends credit, approved by the student)

- [x] **Cap 1 first.** Stop `npm run dev`, delete `backend/undercover.db`, start `npm run dev` as a background command, then `npm run agent -- --cap 1`. Check that the first call is accepted (the `max_completion_tokens` question above), and that the claim has a decision, a payout, a reason of two or three sentences with a policy section, a trail of steps, and a payment where the rule allows one.
- [x] **Then cap 5.** Reseed the same way and run `npm run agent -- --cap 5`. Watch the queue, the run panel and each claim page. Check the other 20 claims stay `waiting`, no claim has two decisions or two payments, and a payout over $1,000 is `awaiting_sign_off` and unpaid.
- [x] Check the credit used on the OpenRouter key before and after, and record it.
- [x] Record the result in `docs/STATUS.md`, including anything the model got wrong, with no prompt tuning. Delete `backend/undercover.db` afterwards.
- [x] If the model fails in a new way, add a stub-model test for it, as `docs/PROCESS.md` asks.

## Risks

- **A different model follows the goal-style instructions differently.** They were never tuned on a live model. I report misses and do not tune. The cap, the missed-claims check, the scoped tools and the harness's own payment step do not depend on the model.
- **The model or provider rejects a parameter** (`reasoning_effort`, `max_completion_tokens`). It shows up on the cap 1 run as a failed run with the reason. The fix is to drop the parameter.
- **`openrouter/free` can route to a model without tool calling.** The harness records the failure, but the run will not produce decisions. Not a fit for this product.
- **Rate limit (429), bad key (401) or empty balance (402).** These reach the harness as model errors and fail the claim or run visibly, after the retries.
- **The $5 limit on the key.** About $4.47 is left. A five-claim run should use a small fraction, but a loop would not be free, and the recursion limits in `harness.py` are what stop a loop.
- **Secrets.** `.env` is git-ignored, nothing prints the key, and the tests use fake keys.

## Commit

One commit after Phase 4. If you approve Phase 5, the live-run result goes in a second commit. No push.
