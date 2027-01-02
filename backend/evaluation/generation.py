"""Isolated developer transport. No production provider selection or library access."""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

ROOTS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "groq": "https://api.groq.com/openai/v1",
    "nvidia": "https://integrate.api.nvidia.com/v1",
}


class Failure(Exception):
    """Only safe classification codes cross the transport boundary."""


@dataclass
class Result:
    text: str
    tokens: int | None
    seconds: float
    attempts: int


class Provider:
    def __init__(self, name, model, key, *, rpm=4, limit=5, transport=None, timeout=35):
        if not key or not model or rpm < 1 or limit < 1:
            raise ValueError("Missing configuration")
        self.name = name
        self.model = model
        self.remaining = limit
        self.interval = 60 / rpm
        self.next_at = 0
        self.errors = 0
        self.client = httpx.Client(
            base_url=ROOTS[name] + "/",
            headers={"x-goog-api-key": key}
            if name == "gemini"
            else {"Authorization": "Bearer " + key},
            timeout=timeout,
            transport=transport,
            trust_env=False,
        )

    def request(self, system, prompt, schema, stream):
        if self.name == "gemini":
            action = "streamGenerateContent?alt=sse" if stream else "generateContent"
            cfg = {
                "temperature": 0.2,
                "maxOutputTokens": 1024,
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
            }
            return f"models/{self.model}:{action}", {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": cfg,
            }
        opts = {"stream_options": {"include_usage": True}} if stream else {}
        if self.model.startswith("openai/gpt-oss"):
            opts["reasoning_effort"] = "low"
        return "chat/completions", dict(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            max_tokens=1024,
            temperature=0.2,
            stream=stream,
            response_format={"type": "json_object"},
            **opts,
        )

    def generate(
        self, system, prompt, schema, on_text: Callable | None = None, *, retries=0
    ):
        stream = on_text is not None
        path, body = self.request(system, prompt, schema, stream)
        started = time.monotonic()
        for attempt in range(1, 2 + min(1, max(0, retries))):
            if self.remaining <= 0 or self.errors >= 2:
                raise Failure("stopped")
            time.sleep(max(0, self.next_at - time.monotonic()))
            self.next_at = time.monotonic() + self.interval
            self.remaining -= 1
            out = []
            tokens = None
            error = "protocol"
            try:
                with self.client.stream("POST", path, json=body) as response:
                    status = response.status_code
                    if status != 200:
                        raise Failure(
                            "rate"
                            if status == 429
                            else "server"
                            if status >= 500
                            else f"http_{status}"
                        )
                    events = (
                        (
                            line[5:].strip()
                            for line in response.iter_lines()
                            if line.startswith("data:")
                        )
                        if stream
                        else [response.read()]
                    )
                    finished = False
                    for event in events:
                        if time.monotonic() - started > 65:
                            raise Failure("timeout")
                        if event == "[DONE]":
                            break
                        data = json.loads(event)
                        if self.name == "gemini":
                            tokens = data.get("usageMetadata", {}).get(
                                "totalTokenCount", tokens
                            )
                            for c in data.get("candidates", []):
                                finished |= c.get("finishReason") == "STOP"
                                for part in c.get("content", {}).get("parts", []):
                                    if not part.get("thought"):
                                        out.append(part.get("text", ""))
                        else:
                            tokens = (data.get("usage") or {}).get(
                                "total_tokens", tokens
                            )
                            for c in data["choices"]:
                                finished |= c.get("finish_reason") == "stop"
                                out.append(
                                    c["delta" if stream else "message"].get("content")
                                    or ""
                                )
                        if stream and out:
                            on_text("".join(out))
                            out.clear()
                    if not finished:
                        raise Failure("incomplete")
                    self.errors = 0
                    return Result(
                        "".join(out),
                        tokens,
                        round(time.monotonic() - started, 3),
                        attempt,
                    )
            except httpx.TimeoutException:
                error = "timeout"
            except httpx.HTTPError:
                error = "network"
            except Failure as exc:
                error = str(exc)
            except (ValueError, KeyError, TypeError, AttributeError):
                error = "protocol"
            self.errors += 1
            if error.startswith("http_") or error == "rate":
                self.remaining = 0
            if (
                stream
                or error not in {"network", "server", "timeout"}
                or not retries
                or attempt == 2
            ):
                raise Failure(error)
