import pytest
from fastapi.testclient import TestClient

from agent import claim, main, queue_agent


@pytest.fixture
def watsonx_settings(monkeypatch) -> dict[str, object]:
    """Replace ChatWatsonx with a fake that records the settings it gets."""
    settings: dict[str, object] = {}
    monkeypatch.setattr(main, "ChatWatsonx", lambda **kwargs: settings.update(kwargs))
    monkeypatch.setenv("WATSONX_URL", "https://eu-de.ml.cloud.ibm.com")
    monkeypatch.setenv("WATSONX_PROJECT_ID", "test-project")
    monkeypatch.setenv("WATSONX_API_KEY", "test-key")
    return settings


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


def test_main_works_the_named_claims(
    api: TestClient, monkeypatch, capsys: pytest.CaptureFixture[str]
) -> None:
    worked: list[tuple[str, int | None]] = []

    def fake_work(claim_id: str, run_id: int | None, make_llm) -> str:
        worked.append((claim_id, run_id))
        return f"{claim_id}: done"

    monkeypatch.setattr(claim, "work", fake_work)
    main.main(["CLM-1001", "CLM-1002"])
    assert worked == [("CLM-1001", None), ("CLM-1002", None)]
    assert capsys.readouterr().out.splitlines() == ["CLM-1001: done", "CLM-1002: done"]


def fake_queue(monkeypatch) -> list[int]:
    caps: list[int] = []

    def fake_run_queue(cap: int, llm, make_claim_llm) -> str:
        caps.append(cap)
        return "The summary."

    monkeypatch.setattr(queue_agent, "run_queue", fake_run_queue)
    monkeypatch.setattr(main, "model", lambda: None)
    return caps


def test_main_runs_the_queue_agent_on_every_waiting_claim(
    api: TestClient, monkeypatch, capsys: pytest.CaptureFixture[str]
) -> None:
    caps = fake_queue(monkeypatch)
    main.main([])
    assert caps == [25]
    assert capsys.readouterr().out.strip() == "The summary."


def test_main_caps_the_run(api: TestClient, monkeypatch) -> None:
    caps = fake_queue(monkeypatch)
    main.main(["--cap", "5"])
    assert caps == [5]


def test_named_claims_win_over_the_cap(api: TestClient, monkeypatch) -> None:
    caps = fake_queue(monkeypatch)
    monkeypatch.setattr(claim, "work", lambda claim_id, run_id, make_llm: claim_id)
    main.main(["CLM-1001", "--cap", "5"])
    assert caps == []


def test_main_with_nothing_waiting_starts_no_run(
    api: TestClient, monkeypatch, capsys: pytest.CaptureFixture[str]
) -> None:
    caps = fake_queue(monkeypatch)
    monkeypatch.setattr(main.client, "call", lambda *args, **kwargs: "[]")
    main.main([])
    assert caps == []
    assert capsys.readouterr().out.strip() == "No claims are waiting."
