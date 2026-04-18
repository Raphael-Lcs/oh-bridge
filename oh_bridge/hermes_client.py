"""Hermes client — HTTP client for the Hermes Chat Completions API.

Uses only stdlib (urllib), no external dependencies.
Handles authentication, timeout, and retry logic.
"""

import json
import ssl
import time
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from oh_bridge.config import BridgeConfig


class HermesClient:
    """HTTP client for the Hermes Chat Completions API.

    Uses only stdlib (urllib), no external dependencies.
    Handles authentication, timeout, and retry logic.

    SSL/TLS:
      - http:// URLs: no SSL context used (plain HTTP)
      - https:// URLs: default SSL context with full certificate verification
    """

    def __init__(self, config: Optional[BridgeConfig] = None):
        self.config = config or BridgeConfig()

    def _make_request(
        self,
        payload: dict,
        timeout: Optional[int] = None,
    ) -> dict:
        """Send a single POST request to the Hermes API.

        For https:// URLs, uses the system's default SSL context with
        full certificate verification. For http:// URLs, no SSL context
        is passed (plain HTTP).
        """
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.hermes_api_key}",
        }

        req = Request(
            self.config.hermes_api_url,
            data=data,
            headers=headers,
            method="POST",
        )

        t = timeout or self.config.hermes_timeout

        # Only create an SSL context for https URLs, and use default
        # verification (don't disable cert checks).
        ctx: Optional[ssl.SSLContext] = None
        if self.config.hermes_api_url.lower().startswith("https://"):
            ctx = ssl.create_default_context()

        try:
            with urlopen(req, timeout=t, context=ctx) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body)
        except HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            raise HermesAPIError(
                f"HTTP {e.code} from Hermes API: {body}",
                status_code=e.code,
            )
        except URLError as e:
            raise HermesAPIError(f"URL error connecting to Hermes: {e.reason}")

    def chat(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
        timeout: Optional[int] = None,
        stream: bool = False,
    ) -> dict:
        """Send a chat completion request with retry logic.

        Args:
            messages: List of {role, content} dicts
            model: Override model name (defaults to config)
            max_tokens: Optional max tokens
            temperature: Sampling temperature (0.0–2.0)
            timeout: Per-request timeout in seconds
            stream: Whether to stream (not yet implemented for stdlib)

        Returns:
            Parsed API response dict

        Raises:
            HermesAPIError: If the request fails after all retries
        """
        payload = {
            "model": model or self.config.hermes_model,
            "messages": messages,
            "temperature": temperature,
            "stream": stream,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        last_error: Optional[HermesAPIError] = None
        for attempt in range(1, self.config.hermes_max_retries + 1):
            try:
                return self._make_request(payload, timeout=timeout)
            except HermesAPIError as e:
                last_error = e
                # Don't retry on client errors (4xx) except 429 (rate limit)
                if 400 <= e.status_code < 500 and e.status_code != 429:
                    raise
                # Exponential backoff
                if attempt < self.config.hermes_max_retries:
                    backoff = 2 ** (attempt - 1)
                    time.sleep(backoff)

        raise HermesAPIError(
            f"Failed after {self.config.hermes_max_retries} attempts: {last_error}"
        )

    def ask(self, question: str, **kwargs) -> str:
        """Simple convenience: send a question, return the answer text.

        Args:
            question: User question string
            **kwargs: Additional params passed to HermesClient.chat

        Returns:
            Extracted response text (empty string on failure)
        """
        messages = [{"role": "user", "content": question}]
        resp = self.chat(messages, **kwargs)
        return self._extract_text(resp)

    @staticmethod
    def _extract_text(resp: dict) -> str:
        """Extract the text content from a chat completion response."""
        try:
            choices = resp.get("choices", [])
            if choices:
                return choices[0].get("message", {}).get("content", "")
        except (AttributeError, TypeError):
            pass
        return ""

    def health_check(self) -> dict:
        """Check if the Hermes API is reachable with a lightweight request.

        Returns:
            Dict with 'ok' (bool) and either 'response' or 'error'
        """
        try:
            resp = self.ask("Say OK in one word.", max_tokens=10, timeout=15)
            return {"ok": True, "response": resp.strip()}
        except HermesAPIError as e:
            return {"ok": False, "error": str(e)}


class HermesAPIError(Exception):
    """Raised when the Hermes API call fails."""

    def __init__(self, message: str, status_code: int = 0):
        super().__init__(message)
        self.status_code = status_code
