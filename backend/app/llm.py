import json
import logging
import os
import urllib.error
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)


def _gemini_api_key() -> str | None:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return key if key else None


def _gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def _build_prompt(question: str, context_blocks: list[dict[str, Any]]) -> str:
    context_text = "\n\n".join(
        [
            f"Document: {item['document']}\n"
            f"Section: {item['section']}\n"
            f"Page: {item['page']}\n"
            f"Content: {item['content']}"
            for item in context_blocks
        ]
    )

    return (
        "You are an official assistant. Answer strictly using the provided context only. "
        "Do not use outside knowledge. If the context is insufficient, answer exactly: "
        '"No official reference found."\n\n'
        f"Question:\n{question}\n\n"
        f"Context:\n{context_text}\n\n"
        "Return only the final answer text."
    )


def generate_answer_with_gemini(question: str, context_blocks: list[dict[str, Any]]) -> str | None:
    api_key = _gemini_api_key()
    if not api_key:
        logger.warning("gemini_key_missing_using_fallback")
        return None

    prompt = _build_prompt(question=question, context_blocks=context_blocks)
    request_body = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "topP": 0.9,
            "maxOutputTokens": 512,
        },
    }

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{_gemini_model()}:generateContent"
        f"?key={api_key}"
    )

    data = json.dumps(request_body).encode("utf-8")
    request = urllib.request.Request(
        url=url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response_body = response.read().decode("utf-8")
        payload = json.loads(response_body)

        candidates = payload.get("candidates", [])
        if not candidates:
            return None

        parts = candidates[0].get("content", {}).get("parts", [])
        text_parts = [part.get("text", "") for part in parts if part.get("text")]
        if not text_parts:
            return None

        answer = "\n".join(text_parts).strip()
        logger.info("gemini_response_ok chars=%s", len(answer))
        return answer if answer else None
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
        logger.warning("gemini_request_failed reason=%s", str(exc))
        return None
