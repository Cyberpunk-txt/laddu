"""Opt-in cloud answers through the OpenAI Responses API."""

from pydantic import SecretStr

from laddu.llm import INSTRUCTIONS, ModelError


def answer(question: str, *, model: str, key: SecretStr | None) -> str:
    """Send only the current question and fixed instructions, without tools."""
    token = key.get_secret_value().strip() if key else ""
    if not token or not token.isascii() or not token.isprintable() or " " in token:
        raise ModelError("Set OPENAI_API_KEY in your environment or .env file.")

    from http.client import HTTPSConnection

    from laddu.llm.http import post

    body = {
        "model": model,
        "instructions": INSTRUCTIONS,
        "input": question,
        "store": False,
        "max_output_tokens": 160,
    }
    if model == "gpt-6-luna":
        body["reasoning"] = {"effort": "none"}

    result = post(
        HTTPSConnection("api.openai.com", timeout=30),
        "/v1/responses",
        body,
        authorization=f"Bearer {token}",
    )
    output = result.get("output")
    if not isinstance(output, list) or result.get("status") != "completed":
        raise ModelError("OpenAI could not finish the answer. Try a shorter question.")
    parts = []
    for item in output:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "refusal":
                raise ModelError("I can't help with that request.")
            if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                parts.append(part["text"])
    if not parts:
        raise ModelError("OpenAI returned no text.")
    return " ".join(parts)
