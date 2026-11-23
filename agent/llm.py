"""The model: watsonx.ai, chosen by the environment."""

import os

from langchain_ibm import ChatWatsonx
from pydantic import SecretStr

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
