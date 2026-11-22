# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount.
- `agent/`: LangChain's `create_agent` on IBM watsonx.ai through `ChatWatsonx`. A queue agent works the whole run and hands each claim to a fresh claim agent through a `work_claim` tool. Model calls are retried with LangChain's `ModelRetryMiddleware`. Both agents reach claims, the policy wording, the claims manual and their instructions only through the backend's API. It uses `ibm/granite-4-h-small` by default, or the watsonx.ai model in the environment variable `MODEL_NAME` if set, with or without a `watsonx/` prefix, such as `watsonx/meta-llama/llama-3-3-70b-instruct`.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.
- Development tooling: code is written with IBM Bob, which chooses its own models for coding help. That has no effect on the agent's runtime model, which is set only by watsonx.ai and `MODEL_NAME` as described above.

Python 3.14 with uv, all in the root `pyproject.toml`. Node 26. The watsonx.ai settings are `WATSONX_API_KEY`, `WATSONX_PROJECT_ID` and `WATSONX_URL` in `.env`.
