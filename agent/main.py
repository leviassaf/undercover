"""The UnderCover Agent: the model and the command line."""

import argparse
import json
import os

from dotenv import load_dotenv
from langchain_ibm import ChatWatsonx
from pydantic import SecretStr

from agent import claim, client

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
    """Work the claims named on the command line, or every waiting claim."""
    parser = argparse.ArgumentParser(description="Run the UnderCover Agent.")
    parser.add_argument(
        "claim_ids", nargs="*", help="claims to work, default all waiting"
    )
    args = parser.parse_args(argv)
    claims = json.loads(client.call("GET", "/api/claims"))
    claim_ids = args.claim_ids or [
        c["claim_id"] for c in claims if c["status"] == "waiting"
    ]
    for claim_id in claim_ids:
        print(claim.work(claim_id, None, model))


if __name__ == "__main__":
    main()
