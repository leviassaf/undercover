import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


@pytest.fixture
def watsonx_settings(monkeypatch) -> dict[str, object]:
    """Replace ChatWatsonx with a fake that records the settings it gets."""
    settings: dict[str, object] = {}
    monkeypatch.setattr(main, "ChatWatsonx", lambda **kwargs: settings.update(kwargs))
    monkeypatch.setenv("WATSONX_URL", "https://eu-de.ml.cloud.ibm.com")
    monkeypatch.setenv("WATSONX_PROJECT_ID", "test-project")
    monkeypatch.setenv("WATSONX_API_KEY", "test-key")
    return settings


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


def test_model_default(watsonx_settings, monkeypatch) -> None:
    monkeypatch.delenv("MODEL_NAME", raising=False)
    main.model()
    assert watsonx_settings["model_id"] == "ibm/granite-4-h-small"
    assert watsonx_settings["project_id"] == "test-project"
    assert watsonx_settings["max_completion_tokens"] == main.WATSONX_MAX_TOKENS


@pytest.mark.parametrize(
    "name",
    ["watsonx/meta-llama/llama-3-3-70b-instruct", "meta-llama/llama-3-3-70b-instruct"],
)
def test_model_name(watsonx_settings, monkeypatch, name) -> None:
    monkeypatch.setenv("MODEL_NAME", name)
    main.model()
    assert watsonx_settings["model_id"] == "meta-llama/llama-3-3-70b-instruct"
