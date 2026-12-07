
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.infrastructure.agent import llm_client


def test_get_client_creates_ollama_client():
    with patch.object(llm_client, "ChatOllama") as mock_chat:
        client, mode = llm_client.get_client("OLLAMA")

    assert client == mock_chat.return_value
    assert mode == "OLLAMA"

    mock_chat.assert_called_once_with(
        model=llm_client.config.MODEL,
        base_url=llm_client.config.OLLAMA_BASE_URL,
        temperature=0,
    )


def test_get_client_is_case_insensitive():
    with patch.object(llm_client, "ChatOllama") as mock_chat:
        client, mode = llm_client.get_client("ollama")

    assert mode == "OLLAMA"
    assert client == mock_chat.return_value


def test_get_client_demo_raises_not_implemented():
    with pytest.raises(NotImplementedError, match="DEMO mode is not implemented"):
        llm_client.get_client("DEMO")


def test_get_client_rejects_unsupported_provider():
    with pytest.raises(ValueError, match="Unsupported LLM provider"):
        llm_client.get_client("UNKNOWN")


def test_describe_mode_ollama():
    result = llm_client.describe_mode("OLLAMA")

    assert result == (
        f"[OLLAMA MODE] model={llm_client.config.MODEL}"
    )


def test_describe_mode_live():
    result = llm_client.describe_mode("LIVE")

    assert result == (
        f"[LIVE MODE] model={llm_client.config.MODEL}"
    )


def test_describe_mode_demo():
    result = llm_client.describe_mode("DEMO")

    assert result == "[DEMO MODE] scripted stand-in, not an LLM"


# ---------------------------------------------------------------------
# FakeClaude stand-in
# ---------------------------------------------------------------------

def test_fake_claude_initializes_messages_alias():
    client = llm_client.FakeClaude()

    assert client.messages is client


def test_fake_claude_first_turn_requests_watchlist_tool():
    client = llm_client.FakeClaude()

    party = {
        "name": "HIZBALLAH",
        "country": "Lebanon",
    }

    response = client.create(
        model="demo",
        max_tokens=100,
        system="screen",
        tools=[],
        messages=[{"content": json.dumps(party)}],
    )

    assert response.stop_reason == "tool_use"
    assert response.content[0].name == "search_watchlist"
    assert response.content[0].input == party


def test_fake_claude_first_turn_uses_empty_default_country():
    client = llm_client.FakeClaude()

    response = client.create(
        model="demo",
        max_tokens=100,
        system="screen",
        tools=[],
        messages=[{"content": json.dumps({"name": "John"})}],
    )

    assert response.content[0].input == {
        "name": "John",
        "country": "",
    }


@pytest.mark.parametrize(
    "score,country_matches,expected",
    [
        (95, True, "LIKELY_MATCH"),
        (90, False, "POTENTIAL_MATCH"),
        (80, True, "POTENTIAL_MATCH"),
        (50, False, "CLEAR"),
    ],
)
def test_fake_claude_second_turn_decision(
    score,
    country_matches,
    expected,
):
    client = llm_client.FakeClaude()

    candidates = [{
        "entry_id": 1001,
        "name_score": score,
        "country_matches": country_matches,
    }]

    response = client.create(
        model="demo",
        max_tokens=100,
        system="screen",
        tools=[],
        messages=[
            {"content": "first turn"},
            {"content": [{"content": json.dumps(candidates)}]},
        ],
    )

    assert response.stop_reason == "end_turn"

    result = json.loads(response.content[0].text)

    assert result["decision"] == expected


def test_fake_claude_second_turn_with_no_candidates():
    client = llm_client.FakeClaude()

    response = client.create(
        model="demo",
        max_tokens=100,
        system="screen",
        tools=[],
        messages=[
            {"content": "first turn"},
            {"content": [{"content": "[]"}]},
        ],
    )

    result = json.loads(response.content[0].text)

    assert result["decision"] == "CLEAR"
    assert result["entry_ids"] == []


# ---------------------------------------------------------------------
# Ollama metrics
# ---------------------------------------------------------------------

def create_response(path="/api/chat", text=None):
    response = MagicMock()
    response.request.url.path = path
    response.text = text or json.dumps({
        "model": "llama3.2:1b",
        "prompt_eval_count": 100,
        "prompt_eval_duration": 2_000_000_000,
        "eval_count": 50,
        "eval_duration": 5_000_000_000,
        "total_duration": 8_000_000_000,
        "load_duration": 1_000_000_000,
    })
    return response


def test_log_ollama_metrics_logs_metrics(caplog):
    response = create_response()

    with caplog.at_level("INFO", logger=llm_client.__name__):
        llm_client.log_ollama_metrics(response)

    response.read.assert_called_once()
    assert "Ollama Metrics" in caplog.text
    assert "llama3.2:1b" in caplog.text
    assert "Prompt tokens: 100" in caplog.text
    assert "Generated tokens: 50" in caplog.text


def test_log_ollama_metrics_ignores_other_endpoint():
    response = create_response(path="/api/generate")

    llm_client.log_ollama_metrics(response)

    response.read.assert_not_called()


def test_log_ollama_metrics_handles_empty_response():
    response = create_response(text="")

    llm_client.log_ollama_metrics(response)

    response.read.assert_called_once()


def test_log_ollama_metrics_handles_zero_generation_duration():
    response = create_response()
    data = json.loads(response.text)
    data["eval_duration"] = 0
    response.text = json.dumps(data)

    llm_client.log_ollama_metrics(response)

    response.read.assert_called_once()


def test_log_ollama_metrics_handles_newline_delimited_json():
    first = {"model": "old"}
    second = {
        "model": "llama3.2:1b",
        "prompt_eval_count": 10,
        "prompt_eval_duration": 1_000_000_000,
        "eval_count": 5,
        "eval_duration": 1_000_000_000,
        "total_duration": 2_000_000_000,
        "load_duration": 0,
    }

    response = create_response(
        text=json.dumps(first) + "\n" + json.dumps(second)
    )

    llm_client.log_ollama_metrics(response)

    response.read.assert_called_once()


def test_log_ollama_metrics_handles_invalid_json(caplog):
    response = create_response(text="not-json")

    with caplog.at_level("ERROR", logger=llm_client.__name__):
        llm_client.log_ollama_metrics(response)

    assert "Failed to capture Ollama metrics" in caplog.text


def test_log_ollama_metrics_handles_response_read_exception(caplog):
    response = create_response()
    response.read.side_effect = RuntimeError("Read failed")

    with caplog.at_level("ERROR", logger=llm_client.__name__):
        llm_client.log_ollama_metrics(response)

    assert "Failed to capture Ollama metrics" in caplog.text
