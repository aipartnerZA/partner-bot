from __future__ import annotations

import time

import pytest

from partner_bot.computer_use.errors import StaleSnapshot
from partner_bot.computer_use.models import Element, Snapshot
from partner_bot.computer_use.snapshot import SnapshotCache


def snapshot(generation: int, count: int = 3, created_at: float | None = None) -> Snapshot:
    if created_at is None:
        created_at = time.monotonic()
    return Snapshot(
        pid=1,
        window_id=2,
        generation=generation,
        elements=tuple(
            Element(index=i, token=f"g{generation}:{i}", role="button", label=f"B{i}")
            for i in range(count)
        ),
        created_at=created_at,
    )


def test_put_truncates_and_marks():
    cache = SnapshotCache(max_elements=2)
    stored = cache.put(snapshot(1, count=4))
    assert len(stored.elements) == 2
    assert stored.truncated is True


def test_ttl_expiry_uses_clock():
    now = [0.0]
    cache = SnapshotCache(ttl_s=5.0, clock=lambda: now[0])
    cache.put(snapshot(1, created_at=0.0))
    assert cache.get(1, 2) is not None
    now[0] = 6.0
    assert cache.get(1, 2) is None


def test_ttl_zero_never_expires():
    cache = SnapshotCache(ttl_s=0, clock=lambda: 10_000.0)
    cache.put(snapshot(1, created_at=0.0))
    assert cache.get(1, 2) is not None


def test_require_token_rejects_missing_and_new_generation():
    cache = SnapshotCache()
    first = cache.put(snapshot(1))
    cache.put(snapshot(2))
    with pytest.raises(StaleSnapshot):
        cache.require_token(first, "g1:0", current=cache.get(1, 2))
    with pytest.raises(StaleSnapshot):
        cache.require_token(first, "missing", current=None)


def test_require_token_accepts_current():
    cache = SnapshotCache()
    current = cache.put(snapshot(1))
    element = cache.require_token(current, "g1:1", current=current)
    assert element.label == "B1"


def test_bounded_entries_evict_oldest():
    cache = SnapshotCache(max_entries=1)
    cache.put(snapshot(1))
    cache.put(
        Snapshot(pid=3, window_id=4, generation=1, elements=(), created_at=time.monotonic())
    )
    assert cache.get(1, 2) is None
    assert cache.get(3, 4) is not None
