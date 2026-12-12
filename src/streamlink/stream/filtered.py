from __future__ import annotations

from threading import Event
from typing import TYPE_CHECKING

from streamlink.stream.stream import StreamIO


if TYPE_CHECKING:
    from streamlink.buffers import Buffer


class FilteredStream(StreamIO):
    """StreamIO mixin for being able to pause read calls while filtering content"""

    buffer: Buffer

    def __init__(self, *args, **kwargs):
        self._event_filter = Event()
        self._event_filter.set()
        super().__init__(*args, **kwargs)

    def read(self, size: int = -1, /) -> bytes:
        read = super().read  # type: ignore[safe-super]
        while True:
            try:
                return read(size)
            except OSError:
                # wait indefinitely until filtering ends
                self._event_filter.wait()
                if self.buffer.closed:
                    break
                # if data is available, try reading again
                if self.buffer.length > 0:
                    continue
                # raise if not filtering and no data available
                raise
        return b""

    def close(self) -> None:
        super().close()
        self._event_filter.set()

    def is_paused(self) -> bool:
        return not self._event_filter.is_set()

    def pause(self) -> None:
        self._event_filter.clear()

    def resume(self) -> None:
        self._event_filter.set()

    def filter_wait(self, timeout=None):
        return self._event_filter.wait(timeout)
