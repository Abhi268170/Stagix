"""Reads token usage out of a Messages API response without changing it."""
import json

from stagix.pricing import Usage


class UsageReader:
    """Collects the model, message id and usage from a response.

    Feed it a streamed response chunk by chunk, or the whole JSON body of a
    non-streamed one. In a stream, usage arrives in `message_start` and is
    updated by cumulative counts in `message_delta`.
    """

    def __init__(self) -> None:
        self._pending = b""
        self._usage: dict = {}
        self.model: str | None = None
        self.message_id: str | None = None

    def feed_stream(self, chunk: bytes) -> None:
        self._pending += chunk
        *lines, self._pending = self._pending.split(b"\n")
        for line in lines:
            if line.startswith(b"data:"):
                self._read_event(line[5:].strip())

    def feed_json(self, body: bytes) -> None:
        try:
            message = json.loads(body)
        except ValueError:
            return
        if isinstance(message, dict):
            self._read_message(message)

    def _read_event(self, data: bytes) -> None:
        try:
            event = json.loads(data)
        except ValueError:
            return
        if not isinstance(event, dict):
            return
        if event.get("type") == "message_start" and isinstance(event.get("message"), dict):
            self._read_message(event["message"])
        elif event.get("type") == "message_delta" and isinstance(event.get("usage"), dict):
            self._merge(event["usage"])

    def _read_message(self, message: dict) -> None:
        self.model = message.get("model") or self.model
        self.message_id = message.get("id") or self.message_id
        if isinstance(message.get("usage"), dict):
            self._merge(message["usage"])

    def _merge(self, usage: dict) -> None:
        for key, value in usage.items():
            if value is not None:
                self._usage[key] = value

    @property
    def usage(self) -> Usage:
        u = self._usage
        written = int(u.get("cache_creation_input_tokens") or 0)
        by_ttl = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
        one_hour = int(by_ttl.get("ephemeral_1h_input_tokens") or 0)
        return Usage(
            input_tokens=int(u.get("input_tokens") or 0),
            output_tokens=int(u.get("output_tokens") or 0),
            cache_read_tokens=int(u.get("cache_read_input_tokens") or 0),
            cache_write_1h_tokens=one_hour,
            cache_write_5m_tokens=max(written - one_hour, 0),
        )
