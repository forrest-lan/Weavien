from __future__ import annotations

from typing import Any


class EventQueueMixin:
    def _queue_for(self, name: str):
        def handler(payload: Any) -> None:
            with self._pending_lock:
                self._append_pending({"name": name, "payload": payload})
        return handler

    @staticmethod
    def _is_ai_terminal(item: dict[str, Any]) -> bool:
        payload = item.get("payload") if isinstance(item, dict) else None
        return bool(item.get("name") == "ai:stream" and isinstance(payload, dict)
                    and payload.get("type") in {"done", "cancelled", "error"})

    @staticmethod
    def _is_ai_delta(item: dict[str, Any]) -> bool:
        payload = item.get("payload") if isinstance(item, dict) else None
        return bool(item.get("name") == "ai:stream" and isinstance(payload, dict)
                    and payload.get("type") == "delta")

    def _append_pending(self, item: dict[str, Any], *, limit: int = 1024) -> None:
        """Bound text backpressure without ever discarding terminal events."""
        if len(self._pending) < limit:
            self._pending.append(item)
            return
        if self._is_ai_delta(item) and self._pending:
            previous = self._pending[-1]
            if self._is_ai_delta(previous):
                left, right = previous["payload"], item["payload"]
                if left.get("id") == right.get("id"):
                    self._pending[-1] = {**previous, "payload": {
                        **left, "text": str(left.get("text") or "") + str(right.get("text") or ""),
                    }}
                    return
        delta_index = next((i for i, old in enumerate(self._pending) if self._is_ai_delta(old)), None)
        if delta_index is not None:
            del self._pending[delta_index]
            self._pending.append(item)
            return
        if self._is_ai_terminal(item):
            # Terminal delivery is more important than the nominal queue bound.
            self._pending.append(item)
            return
        nonterminal = next((i for i, old in enumerate(self._pending) if not self._is_ai_terminal(old)), None)
        if nonterminal is not None:
            del self._pending[nonterminal]
            self._pending.append(item)

    def poll_events(self) -> list[dict[str, Any]]:
        with self._pending_lock:
            pending, self._pending = self._pending, []

        return self._coalesce_events(pending)

    @staticmethod
    def _coalesce_events(pending: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Merge adjacent token deltas without mutating published event data.

        EventBus listeners may retain the original event dictionaries.  The
        transport owns the returned snapshot, not those shared payloads.
        """
        coalesced: list[dict[str, Any]] = []
        for item in pending:
            payload = item.get("payload") if isinstance(item, dict) else None
            is_delta = (
                isinstance(item, dict)
                and item.get("name") == "ai:stream"
                and isinstance(payload, dict)
                and payload.get("type") == "delta"
            )
            if is_delta and coalesced:
                previous = coalesced[-1]
                previous_payload = previous.get("payload") if isinstance(previous, dict) else None
                if (
                    previous.get("name") == "ai:stream"
                    and isinstance(previous_payload, dict)
                    and previous_payload.get("type") == "delta"
                    and previous_payload.get("id") == payload.get("id")
                ):
                    # Copy on write: neither the original item nor its payload
                    # may be changed by coalescing a transport batch.
                    merged_payload = dict(previous_payload)
                    merged_payload["text"] = str(previous_payload.get("text") or "") + str(payload.get("text") or "")
                    coalesced[-1] = {**previous, "payload": merged_payload}
                    continue
            coalesced.append(item)
        return coalesced
