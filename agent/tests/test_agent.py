import os
from decimal import Decimal

import pytest

from agent import api, harness, llm, main, report
from agent.api import ApiError


@pytest.fixture
def watsonx_settings(monkeypatch) -> dict[str, object]:
    """Replace ChatWatsonx with a fake that records the settings it gets."""
    settings: dict[str, object] = {}
    monkeypatch.setattr(llm, "ChatWatsonx", lambda **kwargs: settings.update(kwargs))
    monkeypatch.setenv("WATSONX_URL", "https://eu-de.ml.cloud.ibm.com")
    monkeypatch.setenv("WATSONX_PROJECT_ID", "test-project")
    monkeypatch.setenv("WATSONX_API_KEY", "test-key")
    return settings


def test_model_default(watsonx_settings, monkeypatch) -> None:
    monkeypatch.delenv("MODEL_NAME", raising=False)
    llm.model()
    assert watsonx_settings["model_id"] == "ibm/granite-4-h-small"
    assert watsonx_settings["project_id"] == "test-project"
    assert watsonx_settings["max_completion_tokens"] == llm.WATSONX_MAX_TOKENS


@pytest.mark.parametrize(
    "name",
    ["watsonx/meta-llama/llama-3-3-70b-instruct", "meta-llama/llama-3-3-70b-instruct"],
)
def test_model_name(watsonx_settings, monkeypatch, name) -> None:
    monkeypatch.setenv("MODEL_NAME", name)
    llm.model()
    assert watsonx_settings["model_id"] == "meta-llama/llama-3-3-70b-instruct"


def test_main_works_the_named_claims(backend, monkeypatch, capsys) -> None:
    worked: list[tuple[str, int | None]] = []

    def fake_work(claim_id: str, run_id: int | None, make_llm) -> str:
        worked.append((claim_id, run_id))
        return f"{claim_id}: done"

    monkeypatch.setattr(harness, "work_claim", fake_work)
    main.main(["CLM-1001", "CLM-1002"])
    assert worked == [("CLM-1001", None), ("CLM-1002", None)]
    assert capsys.readouterr().out.splitlines() == ["CLM-1001: done", "CLM-1002: done"]


def fake_queue(monkeypatch) -> list[int]:
    caps: list[int] = []

    def fake_run_queue(cap: int, model, make_claim_llm) -> str:
        caps.append(cap)
        return "The summary."

    monkeypatch.setattr(harness, "run_queue", fake_run_queue)
    monkeypatch.setattr(llm, "model", lambda: None)
    return caps


def test_main_runs_the_queue_agent_on_every_waiting_claim(
    backend, monkeypatch, capsys
) -> None:
    caps = fake_queue(monkeypatch)
    main.main([])
    assert caps == [25]
    assert capsys.readouterr().out.strip() == "The summary."


def test_main_caps_the_run(backend, monkeypatch) -> None:
    caps = fake_queue(monkeypatch)
    main.main(["--cap", "5"])
    assert caps == [5]


def test_named_claims_win_over_the_cap(backend, monkeypatch) -> None:
    caps = fake_queue(monkeypatch)
    monkeypatch.setattr(harness, "work_claim", lambda claim_id, run_id, make_llm: "x")
    main.main(["CLM-1001", "--cap", "5"])
    assert caps == []


def test_main_with_nothing_waiting_starts_no_run(backend, monkeypatch, capsys) -> None:
    caps = fake_queue(monkeypatch)
    monkeypatch.setattr(api, "waiting_claims", lambda: [])
    main.main([])
    assert caps == []
    assert capsys.readouterr().out.strip() == "No claims are waiting."


@pytest.mark.parametrize("cap", ["0", "-3", "x"])
def test_a_cap_must_be_a_positive_number(backend, monkeypatch, cap, capsys) -> None:
    caps = fake_queue(monkeypatch)
    with pytest.raises(SystemExit):
        main.main(["--cap", cap])
    assert caps == []
    assert "--cap" in capsys.readouterr().err


def test_the_environment_wins_over_the_env_file(monkeypatch, tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("MODEL_NAME=from-file\nONLY_IN_FILE=yes\n")
    real = main.load_dotenv
    monkeypatch.setattr(main, "load_dotenv", lambda **kw: real(env_file, **kw))
    monkeypatch.setenv("MODEL_NAME", "from-environment")
    monkeypatch.setenv("ONLY_IN_FILE", "")
    monkeypatch.delenv("ONLY_IN_FILE")
    fake_queue(monkeypatch)
    monkeypatch.setattr(api, "waiting_claims", lambda: [])
    main.main([])
    assert os.environ["MODEL_NAME"] == "from-environment"
    assert os.environ["ONLY_IN_FILE"] == "yes"
    monkeypatch.delenv("ONLY_IN_FILE")


def test_the_api_url_comes_from_the_environment(monkeypatch) -> None:
    api.http.cache_clear()
    monkeypatch.delenv("UNDERCOVER_API_URL", raising=False)
    assert str(api.http().base_url) == "http://localhost:8000"
    api.http.cache_clear()
    monkeypatch.setenv("UNDERCOVER_API_URL", "http://127.0.0.1:8001")
    assert str(api.http().base_url) == "http://127.0.0.1:8001"
    api.http.cache_clear()


def test_the_client_is_reused(monkeypatch) -> None:
    api.http.cache_clear()
    assert api.http() is api.http()
    api.http.cache_clear()


def test_a_backend_error_raises_with_its_status_and_reason(backend) -> None:
    with pytest.raises(ApiError) as raised:
        api.start_claim("CLM-9999")
    assert raised.value.status == 404
    assert str(raised.value) == 'Error 404: {"detail":"Claim not found"}'


def test_a_missing_current_run_is_none(backend) -> None:
    assert api.call("GET", "/api/runs/current") is None


def test_amounts_come_back_as_decimals(backend) -> None:
    assert api.get_claim("CLM-1001")["amount_claimed"] == Decimal("420.00")
    assert isinstance(api.get_claim("CLM-1001")["amount_claimed"], Decimal)


def test_the_report_says_where_a_claim_stands() -> None:
    base = {"claim_id": "CLM-1", "decision": None, "payment": None}
    assert report.report({**base, "status": "in_progress"}) == "CLM-1: in_progress"
    approved = {
        **base,
        "status": "decided",
        "decision": {"decision": "approve", "payout": Decimal("1234.5")},
    }
    assert report.report(approved) == "CLM-1: approved $1,234.50, payment pending"
    declined = {**approved, "decision": {"decision": "decline", "payout": 0}}
    assert report.report(declined) == "CLM-1: declined"
