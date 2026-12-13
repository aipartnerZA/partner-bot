"""Snapshot cache.

Element tokens are valid for exactly one driver snapshot. The cache is the single
place that enforces that rule, plus the context-budget cap from the spec.
"""

from __future__ import annotations

import time
from collections import OrderedDict

from .errors import StaleSnapshot
from .models import Element, Snapshot


class SnapshotCache:
    def __init__(
        self,
        *,
        ttl_s: float = 15.0,
        max_elements: int = 400,
        max_entries: int = 32,
        clock=time.monotonic,
    ) -> None:
        self.ttl_s = max(0.0, ttl_s)
        self.max_elements = max(1, max_elements)
        self.max_entries = max(1, max_entries)
        self._clock = clock
        self._entries: OrderedDict[tuple[int, int], Snapshot] = OrderedDict()

    def put(self, snapshot: Snapshot) -> Snapshot:
        elements = snapshot.elements
        truncated = snapshot.truncated
        if len(elements) > self.max_elements:
            elements = elements[: self.max_elements]
            truncated = True
        if truncated is not snapshot.truncated or elements is not snapshot.elements:
            snapshot = Snapshot(
                pid=snapshot.pid,
                window_id=snapshot.window_id,
                generation=snapshot.generation,
                title=snapshot.title,
                app_name=snapshot.app_name,
                elements=elements,
                truncated=truncated,
                screenshot_path=snapshot.screenshot_path,
                created_at=snapshot.created_at,
                degraded=snapshot.degraded,
                degraded_reason=snapshot.degraded_reason,
            )
        key = (snapshot.pid, snapshot.window_id)
        self._entries[key] = snapshot
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)
        return snapshot

    def get(
        self,
        pid: int,
        window_id: int,
        *,
        allow_expired: bool = False,
    ) -> Snapshot | None:
        key = (pid, window_id)
        snapshot = self._entries.get(key)
        if snapshot is None:
            return None
        if not allow_expired and self._expired(snapshot):
            self._entries.pop(key, None)
            return None
        return snapshot

    def latest(self, pid: int) -> Snapshot | None:
        for (entry_pid, _), snapshot in reversed(self._entries.items()):
            if entry_pid == pid and not self._expired(snapshot):
                return snapshot
        return None

    def require(self, pid: int, window_id: int) -> Snapshot:
        snapshot = self.get(pid, window_id)
        if snapshot is None:
            raise StaleSnapshot(
                token=f"window:{pid}:{window_id}",
                generation=None,
            )
        return snapshot

    def require_token(
        self,
        snapshot: Snapshot,
        token: str,
        *,
        current: Snapshot | None = None,
    ) -> Element:
        """Return the element, or raise ``StaleSnapshot`` if it cannot be trusted.

        ``current`` is the latest cached snapshot for the same window. If it has a
        different generation, the token is stale even if the old snapshot still
        happens to be in hand.
        """

        if current is not None and current.generation != snapshot.generation:
            raise StaleSnapshot(token=token, generation=current.generation)
        for element in snapshot.elements:
            if element.token == token:
                return element
        raise StaleSnapshot(token=token, generation=snapshot.generation)

    def invalidate(self, pid: int, window_id: int) -> None:
        self._entries.pop((pid, window_id), None)

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)

    def _expired(self, snapshot: Snapshot) -> bool:
        if self.ttl_s == 0:
            return False
        return (self._clock() - snapshot.created_at) > self.ttl_s
