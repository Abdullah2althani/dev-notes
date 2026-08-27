"""Shared helpers for talking to the OpenRouter chat completions API."""

import json
import os

import requests
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

DEFAULT_MODEL = "openai/gpt-4o-mini"
STREAMING_MODEL = "deepseek/deepseek-chat-v3-0324:free"


def build_headers():
    return {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }


def notes_to_text(notes_data):
    """Join note texts into a single newline separated block."""
    return "\n".join([note["text"] for note in notes_data])


def _payload(prompt, model, stream):
    return {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": prompt,
            }
        ],
        "stream": stream,
    }


def complete(prompt, model=DEFAULT_MODEL):
    """Run a single chat completion and return the raw response payload."""
    response = requests.post(
        OPENROUTER_URL,
        headers=build_headers(),
        json=_payload(prompt, model, False),
    )

    return response.json()


def complete_text(prompt, model=DEFAULT_MODEL):
    """Run a chat completion and return `{"result": text}` or `{"error": data}`."""
    data = complete(prompt, model)

    if "choices" not in data:
        return {"error": data}

    return {"result": data["choices"][0]["message"]["content"]}


def stream_text(prompt, model=STREAMING_MODEL):
    """Yield the content chunks of a streamed chat completion."""
    response = requests.post(
        OPENROUTER_URL,
        headers=build_headers(),
        json=_payload(prompt, model, True),
        stream=True,
    )

    for line in response.iter_lines():
        if not line:
            continue

        decoded = line.decode("utf-8")

        if not decoded.startswith("data: "):
            continue

        chunk = decoded.replace("data: ", "")

        if chunk == "[DONE]":
            break

        try:
            json_data = json.loads(chunk)

            content = json_data["choices"][0]["delta"].get("content", "")

            if content:
                yield content

        except (json.JSONDecodeError, KeyError, IndexError):
            pass
