"""
Minimal bounded TTL cache (replaces the cachetools.TTLCache dependency).

Entries expire `ttl` seconds after being set. When the cache is full, the least
recently used entry is evicted. Not thread-safe: intended for use from the
plugin's single asyncio event loop.
"""
import time
from collections import OrderedDict
from typing import Any, Callable, Hashable, Optional, Tuple

_MISSING = object()


class TTLCache:
    def __init__(self, maxsize: int, ttl: float, timer: Callable[[], float] = time.monotonic):
        if maxsize <= 0:
            raise ValueError("maxsize must be > 0")
        self.maxsize = maxsize
        self.ttl = ttl
        self._timer = timer
        self._data: "OrderedDict[Hashable, Tuple[float, Any]]" = OrderedDict()

    def _expire(self) -> None:
        now = self._timer()
        for key in [k for k, (expires, _) in self._data.items() if expires <= now]:
            del self._data[key]

    def get(self, key: Hashable, default: Optional[Any] = None) -> Any:
        item = self._data.get(key, _MISSING)
        if item is _MISSING:
            return default
        expires, value = item
        if expires <= self._timer():
            del self._data[key]
            return default
        self._data.move_to_end(key)
        return value

    def __setitem__(self, key: Hashable, value: Any) -> None:
        self._data.pop(key, None)
        if len(self._data) >= self.maxsize:
            self._expire()
            while len(self._data) >= self.maxsize:
                self._data.popitem(last=False)
        self._data[key] = (self._timer() + self.ttl, value)

    def __getitem__(self, key: Hashable) -> Any:
        value = self.get(key, _MISSING)
        if value is _MISSING:
            raise KeyError(key)
        return value

    def __delitem__(self, key: Hashable) -> None:
        del self._data[key]

    def __contains__(self, key: Hashable) -> bool:
        return self.get(key, _MISSING) is not _MISSING

    def __len__(self) -> int:
        self._expire()
        return len(self._data)

    def clear(self) -> None:
        self._data.clear()
