"""Asks a model on Groq for the next action.

The API key is read from the GROQ_API_KEY environment variable. It is sent only to Groq and is
never saved or printed. Only the invented clinic's text is sent.
"""

from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-20b"
SECONDS_BETWEEN_REQUESTS = 8  # stays under 10 requests a minute
LONGEST_WAIT = 120  # a longer wait means that the daily limit is used up
TRIES = 4


class Pause(Exception):
    """Stop for now. Everything so far is saved, and a later run continues from there."""


class GroqError(Exception):
    """Something is wrong that waiting will not fix."""


@dataclass(frozen=True)
class Reply:
    """What the model wrote. This is data: it is read as a number and never executed."""

    text: str
    reasoning: str
    tokens: int


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect, because that could send the key to another address."""

    def redirect_request(self, *args, **kwargs):
        return None


_open = urllib.request.build_opener(_NoRedirects).open


class GroqAgent:
    """An agent that lets a Groq model choose. At most `max_requests` requests in one run."""

    def __init__(self, key: str, model: str = MODEL, max_requests: int = 95,
                 open_url: Callable = _open, sleep: Callable[[float], None] = time.sleep) -> None:
        self._key = key.strip()
        if not self._key or not self._key.isascii() or not self._key.isprintable():
            raise GroqError("GROQ_API_KEY is empty or has characters that a key cannot have")
        self.model = model
        self.requests_left = max_requests
        self._open, self._sleep = open_url, sleep
        self._first = True

    def choose_action(self, history: list[dict[str, str]]) -> Reply:
        """Send the conversation so far and return the model's reply."""
        for attempt in range(1, TRIES + 1):
            if self.requests_left <= 0:
                raise Pause("the request limit for this run is used up")
            if not self._first:
                self._sleep(SECONDS_BETWEEN_REQUESTS)
            self._first = False
            self.requests_left -= 1
            try:
                with self._open(self._request(history), timeout=60) as response:
                    return self._read(response.read())
            except urllib.error.HTTPError as error:
                self._wait_or_stop(error, attempt)
            except (OSError, ValueError) as error:  # no connection, or a broken answer
                if isinstance(getattr(error, "reason", error), ssl.SSLCertVerificationError):
                    raise GroqError("this Python cannot check Groq's security certificate, so "
                                    "nothing was sent. Use another Python, such as "
                                    ".venv/bin/python. With Python from python.org, you can also "
                                    "run its 'Install Certificates.command'") from None
                if attempt == TRIES:
                    raise Pause(f"Groq could not be reached: {self._clean(error)}") from None
                self._sleep(5 * 2 ** attempt)
        raise Pause("Groq is still busy")

    def _request(self, history: list[dict[str, str]]) -> urllib.request.Request:
        body = {"model": self.model, "messages": history, "temperature": 0, "seed": 0,
                "max_completion_tokens": 1024, "reasoning_effort": "low"}
        return urllib.request.Request(URL, json.dumps(body).encode(), {
            "Authorization": f"Bearer {self._key}", "Content-Type": "application/json",
            "User-Agent": "rewardrounds"})

    @staticmethod
    def _read(raw: bytes) -> Reply:
        try:
            data = json.loads(raw)
            message = data["choices"][0]["message"]
            return Reply(str(message.get("content") or ""), str(message.get("reasoning") or ""),
                         int(data["usage"]["total_tokens"]))
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise ValueError("the answer has an unknown form") from error

    def _wait_or_stop(self, error: urllib.error.HTTPError, attempt: int) -> None:
        if error.code == 429:
            try:
                wait = float(error.headers.get("retry-after"))
            except (TypeError, ValueError):
                wait = 60.0
            if wait > LONGEST_WAIT:
                raise Pause("Groq's limit is used up. It asks to wait "
                            f"{wait / 3600:.1f} hours") from None
            if attempt == TRIES:
                raise Pause("Groq keeps saying that there are too many requests") from None
            self._sleep(wait)
        elif error.code >= 500:
            if attempt == TRIES:
                raise Pause(f"Groq has a problem (code {error.code})") from None
            self._sleep(5 * 2 ** attempt)
        elif error.code == 401:
            raise GroqError("Groq did not accept the key. Check GROQ_API_KEY") from None
        else:
            detail = error.read(500).decode("utf-8", "replace")
            raise GroqError(f"Groq refused the request (code {error.code}): "
                            f"{self._clean(detail)}") from None

    def _clean(self, message: object) -> str:
        return str(message).replace(self._key, "***")
