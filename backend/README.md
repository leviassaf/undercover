# UnderCover claims pilot

The backend, the dashboard and the UnderCover Agent for the claims desk.

## Run it

- `npm run dev` starts the backend on http://127.0.0.1:8000 and the dashboard on http://localhost:5173.
- `npm run agent -- --cap 5` runs the queue agent, which works at most five waiting claims. `npm run agent -- CLM-1001 CLM-1002` works the named claims instead. It calls OpenRouter, so it needs `OPENROUTER_API_KEY` in `.env` and uses credit. Start with a small cap.
- `npm run check` runs every check: Python (ruff, pyright, pytest), TypeScript (Prettier, ESLint, tsc, vitest) and the end-to-end tests.
- `npm run e2e` runs only the end-to-end tests. They use their own backend on port 8001 and dashboard on port 5174, with a fresh database, so they never touch your queue.

## Reset the queue

Stop `npm run dev`, then delete `backend/undercover.db`. The next start recreates it with all 25 claims waiting.

On Windows, check that nothing still listens on port 8000 first. A leftover `uvicorn` worker keeps the old database open.
