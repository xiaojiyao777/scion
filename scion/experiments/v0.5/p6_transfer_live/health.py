"""Check the local route or spend the one P6 transfer health generation.

The launcher supplies the same key as the research children. Never emit raw
request/response data, exception text or the inherited credential.
"""

import http.client
import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

MODEL = "gpt-6.2-sol"
EFFORT = "high"
HOST, PORT = "127.0.0.1", 8080
BASE = f"http://{HOST}:{PORT}"
CHAT = "/v1/chat/completions"
MAX_BODY = 1024 * 1024

# Exact minimal function and prompt from p6_transfer/launch.py::preflight.
PROMPT = "Return the word ready in the status field."
TOOL = {
    "name": "check_route",
    "description": "Confirm the client route.",
    "input_schema": {
        "type": "object",
        "properties": {"status": {"type": "string", "enum": ["ready"]}},
        "required": ["status"],
        "additionalProperties": False,
    },
}


def _request(key, path, timeout):
    # Use a direct connection for the catalog and intentionally invalid POST.
    # No credentials may leave loopback, including via redirects.
    conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
        if path == CHAT:
            conn.request("POST", CHAT, body=b"{}", headers=headers)
        else:
            conn.request("GET", path, headers=headers)
        with conn.getresponse() as response:
            raw = response.read(MAX_BODY + 1)
            if len(raw) > MAX_BODY:
                raise ValueError("oversized response")
            body = json.loads(raw)
            return response.status, body if isinstance(body, dict) else {}
    finally:
        conn.close()


def _route(key, result):
    status, catalog = _request(key, "/v1/models", 12)
    result["catalog_http_status"] = status
    if status != 200:
        return "catalog_unavailable"
    rows = catalog.get("data")
    result["registered"] = isinstance(rows, list) and any(
        isinstance(item, dict) and item.get("id") == MODEL for item in rows
    )
    if not result["registered"]:
        return "model_not_listed"
    status, body = _request(key, CHAT, 10)
    result["http_status"] = status
    error = body.get("error")
    if (
        status == 400
        and isinstance(error, dict)
        and error.get("code") == "invalid_request"
    ):
        result["error_code"] = "invalid_request"
        return None
    return "generation_route_unavailable"


def _usage(client, reported):
    usage = client.get_last_usage_metadata()
    if usage is None:
        return None
    # This model field identifies the requested route. It is not a backend revision.
    clean = {"model": MODEL if usage.get("model") == MODEL else None}

    # Scion fills absent optional counters with zero. Preserve unknowns here.
    def nested(parent, field):
        obj = reported.get(parent)
        return obj.get(field) if isinstance(obj, dict) else None

    for name, number in {
        "input_tokens": reported.get("prompt_tokens"),
        "output_tokens": reported.get("completion_tokens"),
        "reasoning_output_tokens": nested(
            "completion_tokens_details", "reasoning_tokens"
        ),
        "cache_read_input_tokens": reported.get(
            "prompt_cache_hit_tokens", nested("prompt_tokens_details", "cached_tokens")
        ),
    }.items():
        clean[name] = (
            number
            if type(number) is int and number >= 0 and usage.get(name) == number
            else None
        )
    return clean


def _probe(key, result):
    from scion.proposal.llm.client import LLMClient
    from scion.proposal.llm.errors import (
        LLMAuthError,
        LLMBalanceError,
        LLMError,
        LLMFormatError,
        LLMProviderError,
        LLMRateLimitError,
        LLMTimeoutError,
        LLMTransportError,
    )

    reported = {}

    def observe(response):
        result["http_status"] = response.status_code
        # The proxy can return a resolved alias. Record agreement without
        # logging arbitrary response text or inferring an actual backend version.
        if response.status_code == 200:
            data = response.read()
            if len(data) <= MAX_BODY:
                body = response.json()
                if isinstance(body, dict) and isinstance(body.get("model"), str):
                    result["response_model_matches_request"] = body["model"] == MODEL
                if isinstance(body, dict) and isinstance(body.get("usage"), dict):
                    reported.update(body["usage"])

    client = LLMClient(model=MODEL, api_key=key, base_url=BASE, timeout_sec=60)
    try:
        sdk = client._get_openai_client()
        if (
            client.model != MODEL
            or client.reasoning_effort != EFFORT
            or client.timeout_sec != 60
            or str(sdk.base_url).rstrip("/") != BASE + "/v1"
            or sdk.max_retries != 0
        ):
            return "configuration_drift"
        sdk._client.follow_redirects = False
        sdk._client.event_hooks["response"].append(observe)
        result["dispatches_upper_bound"] = 1
        value = client.call_with_tool(PROMPT, TOOL)
        if (
            value.get("status") != "ready"
            or (client.get_last_response_diagnostics() or {}).get("selected_tool_name")
            != TOOL["name"]
        ):
            return "unexpected_tool_response"
        if (client.get_last_usage_metadata() or {}).get("model", MODEL) != MODEL:
            return "model_revision_drift"
        return None
    except LLMBalanceError:
        return "provider_quota_or_balance_exhausted"
    except LLMAuthError:
        return "provider_authentication_failure"
    except LLMRateLimitError:
        return "provider_rate_limit"
    except LLMTimeoutError:
        return "provider_timeout"
    except LLMTransportError:
        return "provider_transport_failure"
    except LLMProviderError as exc:
        return (
            "provider_proxy_unavailable"
            if exc.proxy_unavailable
            else "provider_failure"
        )
    except LLMFormatError:
        return "unexpected_tool_response"
    except LLMError:
        return "provider_failure"
    finally:
        result["usage"] = _usage(client, reported)
        client.close()


def _check(argv, result):
    if argv not in (["--route"], ["--probe"]):
        return "invalid_mode"
    expected = {
        "SCION_MODEL": MODEL,
        "SCION_REASONING_EFFORT": EFFORT,
        "SCION_BASE_URL": BASE,
    }
    if any(os.environ.get(k, value) != value for k, value in expected.items()):
        return "configuration_drift"
    key = os.environ.get("SCION_API_KEY", "")
    if not key or not key.isascii() or not key.isprintable() or key.strip() != key:
        return "invalid_credential_input"
    if argv == ["--route"]:
        return _route(key, result)
    # Prevent user proxy settings and timeout overrides from changing the route.
    with patch.dict(os.environ, expected, clear=True):
        return _probe(key, result)


def main(argv):
    result = {
        "model": MODEL,
        "reasoning": EFFORT,
        "route": BASE + CHAT,
        "backend_model_revision_verified": False,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "dispatches_upper_bound": 0,
    }
    try:
        with (
            open(os.devnull, "w") as sink,
            redirect_stdout(sink),
            redirect_stderr(sink),
        ):
            failure = _check(argv, result)
    except TimeoutError:
        failure = "provider_timeout"
    except (http.client.HTTPException, OSError):
        failure = "provider_transport_failure"
    except Exception:  # noqa: BLE001 - never log remote text or credentials
        failure = "health_check_failed"
    result.update(
        success=failure is None,
        error_type=failure,
        finished_utc=datetime.now(timezone.utc).isoformat(),
    )
    print(json.dumps(result, allow_nan=False))
    return 0 if failure is None else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
