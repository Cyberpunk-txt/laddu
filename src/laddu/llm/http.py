"""Bounded JSON requests to fixed endpoints without proxies or redirects."""

import json
from http.client import HTTPConnection, HTTPException
from typing import Any

from laddu.llm import ModelError

MAX_RESPONSE_BYTES = 64 * 1024


def post(
    connection: HTTPConnection,
    path: str,
    body: dict[str, Any],
    *,
    authorization: str | None = None,
) -> dict[str, Any]:
    """Never include request or response bodies in user-visible failures."""
    headers = {"Content-Type": "application/json"}
    if authorization:
        headers["Authorization"] = authorization
    try:
        connection.request("POST", path, json.dumps(body).encode(), headers)
        response = connection.getresponse()
        if response.status in (401, 403):
            raise ModelError("Access denied. Check your API key and model access.")
        if response.status == 404:
            if authorization:
                raise ModelError("Check OPENAI_MODEL and your model access.")
            raise ModelError("Local model missing. Run 'ollama pull qwen2.5:1.5b'.")
        if response.status == 429:
            raise ModelError("The model reached a usage limit. Please try later.")
        if response.status != 200:
            raise ModelError("The model request failed. Check your provider settings.")
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ModelError("The model response was too large.")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ModelError("The model returned an unexpected response.")
        return data
    except TimeoutError:
        raise ModelError(
            "The model took too long to answer. Please try again."
        ) from None
    except (HTTPException, OSError):
        raise ModelError("Could not connect to the selected provider.") from None
    except (ValueError, RecursionError):
        raise ModelError("The model returned an invalid response.") from None
    finally:
        connection.close()
