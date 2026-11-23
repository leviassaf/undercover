# Code standards

## Style

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only where the rules below say a boundary belongs, and never swallow an error you did not check.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.

## Structure

These rules are about where code lives and how errors and money move. No linter checks them, so check them in review.

1. **One API module owns the backend.** `agent/api.py` has one function per endpoint and is the only place that names a path or the base URL. In the dashboard that is `dashboard/src/api.ts`, with the `/api` base in one constant. No other module builds a URL, calls `fetch` or `httpx`, or parses a response.
2. **Errors raise in code and become text only at the tool boundary.** The API module raises on an HTTP error and returns parsed JSON. Plain code lets the exception through. One `wrap_tool_call` middleware turns an API error into text for the model. A tool never checks a string prefix for an error.
3. **Tools live in one module and get their scope from runtime context.** A tool takes only what the model should choose. The claim, run and thread ids come from `runtime.context`, never from a model argument, so an agent cannot act on another claim. A tool that would act on money, or on anything that is a fixed step, is not a tool.
4. **The harness is separate from domain logic.** The module that builds agents, retries models, records steps and handles failures (`agent/harness.py`) holds no wording or business rules. The one-line report is its own module. The command line only parses arguments.
5. **Money is never a float.** Use `Decimal` in code and whole cents in storage. Amounts cross the API as numbers with two decimals, and the agent reads them back as `Decimal`.
6. **Configuration comes from the environment.** The base URL, the model and the keys are read from environment variables with a default. A value set in the environment wins over `.env`, so never use `load_dotenv(override=True)`. Loading `.env` happens in the command line, not when a module is imported.
7. **Fixed steps go in code, judgment goes to the agent.** If a step must always happen, such as paying an approved payout or finishing a run, the harness or the backend does it. An instruction states a goal, its constraints and what done looks like, not a list of steps.
8. **Every failure path ends in a stored state.** A run or a claim that fails must be marked failed through the backend, with the reason, and the traceback is logged. Catch `Exception` only at a boundary that does this, and log it.
9. **Rules the backend enforces are not copied into the agent.** Do not repeat a status list, a retry count or a limit in the agent. Read what the backend stored.
