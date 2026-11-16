"""The UnderCover Agent."""

import os

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool
from langchain_ibm import ChatWatsonx
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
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


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def watsonx_model(model_id: str) -> ChatWatsonx:
    """Return a watsonx.ai model using the WATSONX_* settings in .env."""
    return ChatWatsonx(
        model_id=model_id,
        url=SecretStr(secret_value=os.environ["WATSONX_URL"]),
        project_id=os.environ["WATSONX_PROJECT_ID"],
        api_key=SecretStr(secret_value=os.environ["WATSONX_API_KEY"]),
        max_completion_tokens=WATSONX_MAX_TOKENS,
    )


def chat_model() -> BaseChatModel:
    """Return watsonx.ai if MODEL_NAME starts with watsonx/, else model()."""
    name: str | None = os.getenv("MODEL_NAME")
    if name and name.startswith(WATSONX_PREFIX):
        return watsonx_model(name.removeprefix(WATSONX_PREFIX))
    return model()


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    agent = create_agent(
        llm or chat_model(), tools=[check_backend], system_prompt=SYSTEM_PROMPT
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Claim {claim_id}"}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    return result["messages"][-1].text
