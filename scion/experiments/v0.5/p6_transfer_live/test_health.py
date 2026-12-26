"""Exercise the real frozen client against an in-memory transport only."""

import http.client
import io
import json
import socket

import health
import httpx
import pytest

SECRET = "test-only-private"
RAW = "must-never-be-emitted"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("unexpected real network access")

    monkeypatch.setattr(socket.socket, "connect", unexpected)
    monkeypatch.setenv("SCION_API_KEY", SECRET)
    for name in ("SCION_MODEL", "SCION_BASE_URL", "SCION_REASONING_EFFORT"):
        monkeypatch.delenv(name, raising=False)


def run(capsys, *args):
    code = health.main(list(args))
    captured = capsys.readouterr()
    assert not captured.err and captured.out.count("\n") == 1
    assert SECRET not in captured.out and RAW not in captured.out
    data = json.loads(captured.out)
    assert data["success"] is (code == 0)
    assert data["success"] is (data["error_type"] is None)
    assert data["model"] == "gpt-6.2-sol" and data["reasoning"] == "high"
    return data


@pytest.mark.parametrize("args", [(), ("--route", "--probe"), ("--probe", "--probe")])
def test_select_one_mode(capsys, args):
    assert run(capsys, *args)["error_type"] == "invalid_mode"


@pytest.mark.parametrize(
    "name,value",
    [
        ("SCION_API_KEY", ""),
        ("SCION_API_KEY", "bad\nvalue"),
        ("SCION_MODEL", "other"),
        ("SCION_BASE_URL", "http://example.invalid"),
        ("SCION_REASONING_EFFORT", "low"),
    ],
)
def test_invalid_environment_never_dispatches(capsys, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    for mode in ("--route", "--probe"):
        data = run(capsys, mode)
        assert not data["success"] and data["dispatches_upper_bound"] == 0


@pytest.mark.parametrize(
    "model,status,code,expected",
    [
        (health.MODEL, 400, "invalid_request", None),
        (health.MODEL, 401, SECRET, "generation_route_unavailable"),
        (health.MODEL, 400, RAW, "generation_route_unavailable"),
        (health.MODEL, 200, "invalid_request", "generation_route_unavailable"),
        ("other", 400, "invalid_request", "model_not_listed"),
    ],
)
def test_route_is_non_generating(capsys, monkeypatch, model, status, code, expected):
    seen = []

    class Connection:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 8080)

        def request(self, method, path, *, body=None, headers):
            assert headers["Authorization"] == "Bearer " + SECRET
            seen.append((method, path, body))

        def getresponse(self):
            catalog = len(seen) == 1
            payload = (
                {"data": [{"id": model}]}
                if catalog
                else {"error": {"code": code, "message": RAW}}
            )
            stream = io.BytesIO(json.dumps(payload).encode())
            stream.status = 200 if catalog else status
            return stream

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPConnection", Connection)
    data = run(capsys, "--route")
    assert data["error_type"] == expected
    assert data["dispatches_upper_bound"] == 0
    expected_requests = [("GET", "/v1/models", None)]
    if model == health.MODEL:
        expected_requests.append(("POST", "/v1/chat/completions", b"{}"))
    assert seen == expected_requests


def response(model=health.MODEL, tool="check_route", status="ready"):
    function = {"name": tool, "arguments": json.dumps({"status": status})}
    return {
        "id": RAW,
        "object": "chat.completion",
        "created": 8,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {"id": RAW, "type": "function", "function": function}
                    ],
                },
                "finish_reason": "tool_calls",
            }
        ],
        "usage": {
            "prompt_tokens": 62,
            "completion_tokens": 18,
            "total_tokens": 80,
            "prompt_tokens_details": {"cached_tokens": 4},
            "completion_tokens_details": {"reasoning_tokens": 3},
        },
    }


def probe(capsys, monkeypatch, status, body):
    attempts = []

    def handle_request(self, request):
        attempts.append(request)
        if status is None:
            raise httpx.ReadTimeout(SECRET, request=request)
        return httpx.Response(
            status, json=body, headers={"location": "http://example.invalid/"}
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle_request)
    monkeypatch.setenv("HTTP_PROXY", "http://example.invalid/")
    monkeypatch.setenv("SCION_LLM_TIMEOUT_SEC", "1")
    result = run(capsys, "--probe")
    assert len(attempts) == 1, result
    request = attempts[0]
    assert str(request.url) == "http://127.0.0.1:8080/v1/chat/completions"
    assert request.method == "POST"
    assert request.headers["Authorization"] == "Bearer " + SECRET
    assert request.extensions["timeout"]["read"] == 60
    payload = json.loads(request.content)
    assert payload["model"] == health.MODEL
    assert payload["reasoning_effort"] == "high"
    assert payload["messages"][-1] == {"role": "user", "content": health.PROMPT}
    assert payload["tools"][0]["function"]["name"] == "check_route"
    assert result["dispatches_upper_bound"] == 1
    return result


@pytest.mark.parametrize("model", [health.MODEL, RAW])
def test_one_generation_alias_is_only_an_observation(capsys, monkeypatch, model):
    data = probe(capsys, monkeypatch, 200, response(model=model))
    assert data["success"], data
    assert data["response_model_matches_request"] is (model == health.MODEL)
    assert data["usage"] == {
        "model": health.MODEL,
        "input_tokens": 62,
        "output_tokens": 18,
        "cache_read_input_tokens": 4,
        "reasoning_output_tokens": 3,
    }


@pytest.mark.parametrize(
    "status,body,expected",
    [
        (200, response(tool=RAW), "unexpected_tool_response"),
        (200, response(status=SECRET), "unexpected_tool_response"),
        (401, {"error": {"message": SECRET}}, "provider_authentication_failure"),
        (
            401,
            {"error": {"message": "Not authenticated. Please login first at /"}},
            "provider_proxy_unavailable",
        ),
        (429, {"error": {"message": RAW}}, "provider_rate_limit"),
        (
            429,
            {"error": {"type": "usage_limit_reached", "message": RAW}},
            "provider_quota_or_balance_exhausted",
        ),
        (503, {"error": {"message": RAW}}, "provider_failure"),
        (307, {"error": {"message": RAW}}, "provider_failure"),
        (None, None, "provider_timeout"),
    ],
)
def test_no_retry_no_raw_failure(capsys, monkeypatch, status, body, expected):
    data = probe(capsys, monkeypatch, status, body)
    assert data["error_type"] == expected
    assert data.get("http_status") == status


def test_unknown_tokens_not_counted_as_zero(capsys, monkeypatch):
    body = response()
    body["usage"] = {"prompt_tokens": 62, "completion_tokens": 18}
    data = probe(capsys, monkeypatch, 200, body)
    assert data["success"] and data["backend_model_revision_verified"] is False
    assert data["usage"]["cache_read_input_tokens"] is None
    assert data["usage"]["reasoning_output_tokens"] is None
    assert data["usage"]["input_tokens"] == 62


def test_normalized_model_drift_failed_after_one_dispatch(capsys, monkeypatch):
    from scion.proposal.llm.client import LLMClient

    monkeypatch.setattr(
        LLMClient, "get_last_usage_metadata", lambda client: {"model": RAW}
    )
    data = probe(capsys, monkeypatch, 200, response())
    assert data["error_type"] == "model_revision_drift"
    assert data["usage"]["model"] is None


def test_unexpected_sdk_retries_rejected_before_dispatch(capsys, monkeypatch):
    from scion.proposal.llm.client import LLMClient

    original = LLMClient._get_openai_client

    def changed(client):
        sdk = original(client)
        sdk.max_retries = 1
        return sdk

    monkeypatch.setattr(LLMClient, "_get_openai_client", changed)
    data = run(capsys, "--probe")
    assert data["error_type"] == "configuration_drift"
    assert data["dispatches_upper_bound"] == 0
