"""Optional Anthropic Messages transport. Only the player's selected session uses it."""

import copy
import http.client
import json
import os
import socket
import threading

MODEL = "claude-sonnet-5-6"
KEY = "ANTHROPIC_API_KEY"
INCOMPLETE = "Claude did not complete the reply. No effects were sent."


class ClaudeError(RuntimeError):
    """Only fixed messages, never API response bodies or request headers."""

    def __init__(self, en=INCOMPLETE, ru="Ответ Claude не получен. Изменения не применены."):
        super().__init__(en)
        self.messages = (en, ru)


def matches_structure(data, field):
    """Reject undeclared fields before the game validates votes and reactions."""
    kind = field["type"]
    if kind == "object":
        props = field["properties"]
        return (
            isinstance(data, dict)
            and data.keys() == props.keys()
            and all(matches_structure(data[k], prop) for k, prop in props.items())
        )
    if kind == "array":
        return isinstance(data, list) and all(matches_structure(row, field["items"]) for row in data)
    return (kind == "string" and isinstance(data, str)) or (kind == "integer" and type(data) is int)


def payload(prompt, shape):
    # Anthropic supports minItems=1 but not maxItems. Keep the original limit
    # in council.validate, including on single-recipient letters.
    schema = copy.deepcopy(shape)
    lines = schema["properties"].get("lines")
    if lines and "maxItems" in lines:
        limit = lines.pop("maxItems")
        lines["description"] = f"At most {limit} lines. Give only one speech in a private letter."
    return {
        "model": MODEL,
        "max_tokens": 8192,
        "stream": True,
        "system": "Write historical game dialogue. Return only the requested structured reply. Never use tools.",
        "messages": [{"role": "user", "content": prompt}],
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": schema}},
    }


def events(response):
    """Read UTF-8 SSE frames with a bound on the whole response, including non-text blocks."""
    remaining = 4 * 1024 * 1024
    data = []
    while True:
        line = response.readline(remaining + 1)
        if not line:
            return
        remaining -= len(line)
        if remaining < 0:
            raise ValueError("Oversized Claude event stream.")
        line = line.rstrip(b"\r\n")
        if line.startswith(b"data:"):
            data.append(line[5:].lstrip(b" "))
        elif not line and data:
            event = json.loads(b"\n".join(data))
            data.clear()
            if not isinstance(event, dict):
                raise ValueError(INCOMPLETE)
            yield event


def exchange(response, progress):
    started = done = False
    index = 0
    block = None
    body = ""
    for event in events(response):
        kind = event["type"]
        if kind == "ping":
            continue
        if kind == "error":
            raise ClaudeError()
        if kind == "message_start" and not started:
            msg = event["message"]
            if msg["role"] != "assistant" or msg["model"] != MODEL or msg.get("content"):
                raise ClaudeError()
            started = True
        elif not started:
            raise ValueError(INCOMPLETE)
        elif kind == "message_stop" and done and body:
            result = json.loads(body)
            if not isinstance(result, dict):
                raise ValueError(INCOMPLETE)
            return result
        elif done:
            raise ValueError(INCOMPLETE)
        elif kind == "message_delta" and block is None:
            reason = event["delta"].get("stop_reason")
            if reason is not None:
                if reason != "end_turn":
                    raise ClaudeError()
                done = True
        elif event.get("index") != index:
            raise ValueError(INCOMPLETE)
        elif kind == "content_block_start" and block is None:
            content = event["content_block"]
            block = content["type"]
            if block == "text":
                if body or content.get("text", ""):
                    raise ValueError(INCOMPLETE)
            elif block not in ("thinking", "redacted_thinking"):
                raise ValueError(INCOMPLETE)
        elif kind == "content_block_delta" and block:
            if block != "text":
                continue
            if event["delta"]["type"] != "text_delta":
                raise ValueError(INCOMPLETE)
            body += event["delta"]["text"]
            if len(body) > 65536:
                raise ValueError(INCOMPLETE)
            progress(body)
        elif kind == "content_block_stop" and block:
            index += 1
            block = None
        else:
            raise ValueError(INCOMPLETE)
    raise ClaudeError()


def request(prompt, shape, preview):
    key = os.environ.get(KEY, "").strip()
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise ClaudeError("Check your Anthropic API key.", "Проверьте ключ API Anthropic.")
    conn = http.client.HTTPSConnection("api.anthropic.com", timeout=60)

    def interrupt():
        sock = conn.sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    preview.abort = interrupt
    watchdog = threading.Timer(125, preview.cancel)
    watchdog.start()
    try:
        if preview.cancelled:
            raise ClaudeError()
        conn.request(
            "POST",
            "/v1/messages",
            json.dumps(payload(prompt, shape), ensure_ascii=False).encode("utf-8"),
            {"Content-Type": "application/json", "anthropic-version": "2026-10-21", "x-api-key": key},
        )
        with conn.getresponse() as response:
            if response.status in (401, 403):
                raise ClaudeError(
                    "Anthropic denied access. Check your API key and model access.",
                    "Anthropic отказал в доступе. Проверьте ключ API и доступ к модели.",
                )
            if response.status == 429:
                raise ClaudeError(
                    "Claude rate or usage limit reached. Try again later.",
                    "Достигнут лимит запросов Claude. Повторите позже.",
                )
            if response.status != 200:
                raise ClaudeError(
                    f"Claude request failed (HTTP {response.status}). No effects were sent.",
                    f"Ошибка Claude (HTTP {response.status}). Изменения не применены.",
                )
            result = exchange(response, preview.update)
            if not matches_structure(result, shape):
                raise ClaudeError()
            return result
    except (
        OSError,
        http.client.HTTPException,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RecursionError,
    ):
        # Neither a server error body nor an HTTP header belongs in the game or local diagnostics.
        raise ClaudeError() from None
    finally:
        watchdog.cancel()
        preview.abort = None
        conn.close()
