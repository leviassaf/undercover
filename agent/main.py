"""The UnderCover Agent: the model and the command line."""

import argparse
import json
import os

from dotenv import load_dotenv
from langchain_ibm import ChatWatsonx
from pydantic import SecretStr

from agent import claim, client, queue_agent

load_dotenv(override=True)

DEFAULT_MODEL = "ibm/granite-4-h-small"
WATSONX_PREFIX = "watsonx/"
WATSONX_MAX_TOKENS = 4096


def model() -> ChatWatsonx:
    """Return the watsonx.ai model in MODEL_NAME, or Granite 4 H Small by default."""
    name = os.getenv("MODEL_NAME") or DEFAULT_MODEL
    return ChatWatsonx(
        model_id=name.removeprefix(WATSONX_PREFIX),
        url=SecretStr(secret_value=os.environ["WATSONX_URL"]),
        project_id=os.environ["WATSONX_PROJECT_ID"],
        api_key=SecretStr(secret_value=os.environ["WATSONX_API_KEY"]),
        max_completion_tokens=WATSONX_MAX_TOKENS,
    )


def main(argv: list[str] | None = None) -> None:
    """Work the named claims one by one, or run the queue agent on the queue."""
    parser = argparse.ArgumentParser(description="Run the UnderCover Agent.")
    parser.add_argument("claim_ids", nargs="*", help="claims to work, no queue agent")
    parser.add_argument(
        "--cap", type=int, help="most claims to work in a run, default all waiting"
    )
    args = parser.parse_args(argv)
    if args.claim_ids:
        for claim_id in args.claim_ids:
            print(claim.work(claim_id, None, model))
        return
    waiting = [
        c
        for c in json.loads(client.call("GET", "/api/claims"))
        if c["status"] == "waiting"
    ]
    cap = args.cap or len(waiting)
    if cap < 1:
        print("No claims are waiting.")
        return
    print(queue_agent.run_queue(cap, model(), model))


if __name__ == "__main__":
    main()
