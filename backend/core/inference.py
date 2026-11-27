"""Single canonical local inference boundary.

Air-gapped: only the local llama-server (default port 8080) or an explicitly
configured Ollama endpoint is contacted. No internet, no external API, no ambient
proxy env var is honoured.

The Brain is instructed via ``chat_json``; every structured answer is returned as
text so the caller's own pydantic contract validates it.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from typing import Any

AURA_INFERENCE_URL = os.environ.get(
    "AURA_INFERENCE_URL", "http://127.0.0.1:8080"
).rstrip("/")
MODEL_NAME = os.environ.get("AURA_MODEL_NAME", "aura-qwen:q4")

# Ollama is only used when the operator explicitly configured :11434.
IS_OLLAMA = ":11434" in AURA_INFERENCE_URL

DEFAULT_TIMEOUT = 180


def _open(request: urllib.request.Request, timeout: float):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(request, timeout=timeout)


def _post_json(path: str, payload: dict, timeout: float = DEFAULT_TIMEOUT) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        AURA_INFERENCE_URL + path,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with _open(request, timeout) as response:
        raw = response.read(1_048_576)
    if len(raw) > 1_048_576:
        raise ValueError("Oversized inference response")
    return json.loads(raw)


def _llama_arguments(schema: dict | None, temperature: float, num_predict: int) -> dict:
    payload: dict[str, Any] = {
        "model": MODEL_NAME,
        "stream": False,
        "temperature": temperature,
        "max_tokens": num_predict,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if schema:
        payload["response_format"] = {"type": "json_object", "schema": schema}
    return payload


def _ollama_arguments(schema: dict | None, temperature: float, num_predict: int) -> dict:
    payload: dict[str, Any] = {
        "model": MODEL_NAME,
        "stream": False,
        "think": False,
        "format": schema,
        "options": {
            "temperature": temperature,
            "seed": 17,
            "num_predict": num_predict,
            "num_ctx": int(os.environ.get("AURA_NUM_CTX", "4096")),
        },
        "keep_alive": "20m",
    }
    return payload


def chat_json(
    messages: list[dict[str, str]],
    *,
    schema: dict | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    temperature: float = 0.0,
    num_predict: int = 768,
) -> tuple[str, dict]:
    """Return (content, profile). ``profile`` is best-effort timing metadata."""
    started = time.perf_counter()
    profile: dict[str, Any] = {"model": MODEL_NAME, "endpoint": AURA_INFERENCE_URL}
    try:
        if IS_OLLAMA:
            data = _post_json(
                "/api/chat",
                {**_ollama_arguments(schema, temperature, num_predict), "messages": messages},
                timeout,
            )
            content = data.get("message", {}).get("content", "")
            for key in (
                "total_duration", "load_duration", "prompt_eval_count",
                "prompt_eval_duration", "eval_count", "eval_duration", "done_reason",
            ):
                if key in data:
                    profile[key] = data[key]
        else:
            data = _post_json(
                "/v1/chat/completions",
                {**_llama_arguments(schema, temperature, num_predict), "messages": messages},
                timeout,
            )
            choices = data.get("choices") or []
            if not choices:
                raise ValueError("Inference backend returned no choices")
            content = choices[0].get("message", {}).get("content", "")
            usage = data.get("usage") or {}
            profile["eval_count"] = usage.get("completion_tokens")
            profile["prompt_eval_count"] = usage.get("prompt_tokens")
        profile["wall_seconds"] = round(time.perf_counter() - started, 3)
        return strip_reasoning(content), profile
    except Exception:
        profile["wall_seconds"] = round(time.perf_counter() - started, 3)
        raise


def strip_reasoning(content: str) -> str:
    """Remove hidden reasoning blocks if the local model accidentally emitted them."""
    return re.sub(r"<think(?:ing)?>.*?</think(?:ing)?>", "", content, flags=re.DOTALL).strip()


def multimodal_messages(text: str, image_b64: str) -> list[dict]:
    """Build a vision request compatible with either local backend.

    Ollama expects an ``images`` list on the message; llama-server expects
    OpenAI-style content parts with a data-URI ``image_url`` and requires a
    local mmproj file to actually accept images.
    """
    if IS_OLLAMA:
        return [{"role": "user", "content": text, "images": [image_b64]}]
    return [{
        "role": "user",
        "content": [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + image_b64}},
        ],
    }]


def available() -> bool:
    """Cheap loopback health probe; never raises."""
    try:
        request = urllib.request.Request(AURA_INFERENCE_URL + "/health", method="GET")
        with _open(request, 2.0) as response:
            return response.status == 200
    except Exception:
        return False
