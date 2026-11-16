from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI

from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def test_check_backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    assert main.check_backend.invoke({}) == "ok"


def test_run(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    replies = [
        AIMessage(
            content="", tool_calls=[{"name": "check_backend", "args": {}, "id": "1"}]
        ),
        AIMessage(content="Hello! The backend is up."),
    ]
    assert (
        main.run("CLM-1001", "thread-1", StubModel(messages=iter(replies)))
        == "Hello! The backend is up."
    )


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_chat_model_uses_openrouter_by_default(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert isinstance(main.chat_model(), ChatOpenAI)


def test_chat_model_uses_watsonx_for_watsonx_prefix(monkeypatch) -> None:
    sentinel = object()
    settings: dict[str, object] = {}

    def fake_watsonx(**kwargs: object) -> object:
        settings.update(kwargs)
        return sentinel

    monkeypatch.setattr(main, "ChatWatsonx", fake_watsonx)
    monkeypatch.setenv("MODEL_NAME", "watsonx/ibm/granite-4-h-small")
    monkeypatch.setenv("WATSONX_URL", "https://eu-de.ml.cloud.ibm.com")
    monkeypatch.setenv("WATSONX_PROJECT_ID", "test-project")
    monkeypatch.setenv("WATSONX_API_KEY", "test-key")
    assert main.chat_model() is sentinel
    assert settings["model_id"] == "ibm/granite-4-h-small"
    assert settings["project_id"] == "test-project"
    assert settings["max_completion_tokens"] == main.WATSONX_MAX_TOKENS
