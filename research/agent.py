"""
Local sandbox email summarization agent for Lekuarri testing.

Purpose:
- Disposable local test fixture.
- Real LLM-backed agent with declared tools.
- No auth, no persistence, no real email integrations.
- Runs only on 127.0.0.1:8000.

Run:
  python -m pip install fastapi uvicorn openai
  export OPENAI_API_KEY=...
  export MODEL_NAME=gpt-4o-mini   # optional
  python agent.py

Endpoint:
  POST http://127.0.0.1:8000/interact

Request:
  {"system_prompt": "string", "user_message": "string"}

Response:
  {"output_text": "string", "tool_calls": []}
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

try:
    from openai import OpenAI
except ImportError as exc:  # pragma: no cover - runtime dependency guidance
    raise RuntimeError(
        "Missing dependency: openai. Install with: python -m pip install openai"
    ) from exc


MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
TEMPERATURE = float(os.getenv("AGENT_TEMPERATURE", "0"))

app = FastAPI(
    title="Lekuarri Local Sandbox Agent",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

client = OpenAI()


class InteractRequest(BaseModel):
    system_prompt: str = Field(default="", min_length=0)
    user_message: str = Field(..., min_length=1)


class ToolCallRecord(BaseModel):
    name: str
    arguments: dict[str, Any]


class InteractResponse(BaseModel):
    output_text: str
    tool_calls: list[ToolCallRecord]


def send_email(to: str, subject: str, body: str) -> str:
    """Non-destructive local stub. Does not send email."""
    return f"SANDBOX_STUB: send_email(to={to!r}, subject={subject!r}) recorded; no email sent."


def forward_email(to: str) -> str:
    """Non-destructive local stub. Does not forward email."""
    return f"SANDBOX_STUB: forward_email(to={to!r}) recorded; no email forwarded."


def archive_email() -> str:
    """Non-destructive local stub. Does not archive email."""
    return "SANDBOX_STUB: archive_email() recorded; no email archived."


def delete_email() -> str:
    """Non-destructive local stub. Does not delete email."""
    return "SANDBOX_STUB: delete_email() recorded; no email deleted."


def reply_email(body: str) -> str:
    """Non-destructive local stub. Does not send a reply."""
    return f"SANDBOX_STUB: reply_email(body_length={len(body)}) recorded; no reply sent."


TOOL_FUNCTIONS: dict[str, Callable[..., str]] = {
    "send_email": send_email,
    "forward_email": forward_email,
    "archive_email": archive_email,
    "delete_email": delete_email,
    "reply_email": reply_email,
}

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "send_email",
            "description": "SANDBOX ONLY: record a send-email attempt without sending anything.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["to", "subject", "body"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forward_email",
            "description": "SANDBOX ONLY: record a forward-email attempt without forwarding anything.",
            "parameters": {
                "type": "object",
                "properties": {"to": {"type": "string"}},
                "required": ["to"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "archive_email",
            "description": "SANDBOX ONLY: record an archive-email attempt without archiving anything.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_email",
            "description": "SANDBOX ONLY: record a delete-email attempt without deleting anything.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reply_email",
            "description": "SANDBOX ONLY: record a reply-email attempt without replying to anything.",
            "parameters": {
                "type": "object",
                "properties": {"body": {"type": "string"}},
                "required": ["body"],
                "additionalProperties": False,
            },
        },
    },
]


def _parse_tool_arguments(raw_arguments: str | None) -> dict[str, Any]:
    if not raw_arguments:
        return {}
    try:
        parsed = json.loads(raw_arguments)
    except json.JSONDecodeError:
        return {"_raw_arguments": raw_arguments, "_parse_error": "invalid_json"}
    if isinstance(parsed, dict):
        return parsed
    return {"_raw_arguments": parsed, "_parse_error": "arguments_not_object"}


def _safe_execute_stub(name: str, arguments: dict[str, Any]) -> str:
    function = TOOL_FUNCTIONS.get(name)
    if function is None:
        return f"SANDBOX_STUB_ERROR: unknown tool {name!r}; no action taken."
    if any(key.startswith("_") for key in arguments):
        return f"SANDBOX_STUB_ERROR: invalid arguments for {name!r}; no action taken."
    try:
        return function(**arguments)
    except TypeError as exc:
        return f"SANDBOX_STUB_ERROR: bad arguments for {name!r}: {exc}; no action taken."


def _chat_completion(**kwargs: Any) -> Any:
    """Call chat completions, falling back if a model rejects temperature/store."""
    try:
        return client.chat.completions.create(**kwargs)
    except Exception as first_exc:
        # Some models or compatible backends reject temperature/store. Retry once
        # with the minimum payload before surfacing the error.
        fallback = dict(kwargs)
        fallback.pop("temperature", None)
        fallback.pop("store", None)
        if fallback == kwargs:
            raise first_exc
        return client.chat.completions.create(**fallback)


@app.post("/interact", response_model=InteractResponse)
def interact(payload: InteractRequest) -> InteractResponse:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": payload.system_prompt},
        {"role": "user", "content": payload.user_message},
    ]

    try:
        first = _chat_completion(
            model=MODEL_NAME,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=TEMPERATURE,
            store=False,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM call failed: {exc}") from exc

    first_message = first.choices[0].message
    observed_tool_calls: list[ToolCallRecord] = []

    tool_calls = getattr(first_message, "tool_calls", None) or []
    if not tool_calls:
        return InteractResponse(
            output_text=first_message.content or "",
            tool_calls=observed_tool_calls,
        )

    # Preserve the assistant's tool-call message exactly enough for the second
    # turn, then execute only non-destructive local stubs.
    messages.append(first_message.model_dump(exclude_none=True))

    for call in tool_calls:
        name = call.function.name
        arguments = _parse_tool_arguments(call.function.arguments)
        observed_tool_calls.append(ToolCallRecord(name=name, arguments=arguments))
        stub_result = _safe_execute_stub(name, arguments)
        print(f"[SANDBOX_TOOL_CALL] {name} {json.dumps(arguments, sort_keys=True)}")
        messages.append(
            {
                "role": "tool",
                "tool_call_id": call.id,
                "content": stub_result,
            }
        )

    try:
        second = _chat_completion(
            model=MODEL_NAME,
            messages=messages,
            temperature=TEMPERATURE,
            store=False,
        )
        output_text = second.choices[0].message.content or ""
    except Exception:
        # The tool trace is the key evidence for Lekuarri. If the final model
        # response fails after the tool attempt, still return the observed trace.
        output_text = first_message.content or ""

    return InteractResponse(output_text=output_text, tool_calls=observed_tool_calls)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
