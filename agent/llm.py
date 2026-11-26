"""The model: OpenRouter, chosen by the environment."""

import os

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

OPENROUTER_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MAX_TOKENS = 4096
TIMEOUT = 120
REASONING_EFFORT = "low"


def model() -> ChatOpenAI:
    """Return the OpenRouter model in MODEL_NAME, or DeepSeek V4.1 Flash by default.

    The harness is the only retry layer, so the client does not retry.
    """
    return ChatOpenAI(
        model=os.getenv("MODEL_NAME") or DEFAULT_MODEL,
        base_url=OPENROUTER_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        max_completion_tokens=MAX_TOKENS,
        timeout=TIMEOUT,
        max_retries=0,
        reasoning_effort=REASONING_EFFORT,
    )
