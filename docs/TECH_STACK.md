# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount.
- `agent/`: LangChain's `create_agent` on OpenRouter through `ChatOpenAI` (OpenRouter speaks the OpenAI API). A queue agent works the whole run and hands each claim to a fresh claim agent through a `work_claim` tool. Model calls are retried with LangChain's `ModelRetryMiddleware`, and the client itself does not retry. Both agents reach claims, the policy wording, the claims manual and their instructions only through the backend's API. It uses `deepseek/deepseek-v4.1-flash` at low reasoning effort by default, or the OpenRouter model in the environment variable `MODEL_NAME` if set, used exactly as written, such as `openrouter/free` or `ibm-granite/granite-4.2-8b`.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.
- Development tooling: code is written with IBM Bob, which chooses its own models for coding help. That has no effect on the agent's runtime model, which is set only by OpenRouter and `MODEL_NAME` as described above.

Python 3.14 with uv, all in the root `pyproject.toml`. Node 26. The model setting is `OPENROUTER_API_KEY` in `.env`. The watsonx.ai packages stay installed because two course notebooks use them, but the product does not.
