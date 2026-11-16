"""The UnderCover Agent."""

import os

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool
from langchain_ibm import ChatWatsonx
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
DEFAULT_MODEL = "ibm/granite-4-h-small"
WATSONX_PREFIX = "watsonx/"
WATSONX_MAX_TOKENS = 4096
SYSTEM_PROMPT = """You are the UnderCover Agent.
Check that the backend is running, then say hello."""


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=10)


@tool
def check_backend() -> str:
    """Check whether the UnderCover backend is running."""
    with backend() as client:
        response = client.get("/api/health")
    response.raise_for_status()
    return response.json()["status"]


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


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    agent = create_agent(
        llm or model(), tools=[check_backend], system_prompt=SYSTEM_PROMPT
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Claim {claim_id}"}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    return result["messages"][-1].text
