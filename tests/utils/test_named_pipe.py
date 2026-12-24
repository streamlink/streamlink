from __future__ import annotations

import os
import threading
from contextlib import closing
from typing import TYPE_CHECKING
from unittest.mock import Mock, call

import pytest

from streamlink.utils.named_pipe import NamedPipe, NamedPipePosix, NamedPipeWindows


try:
    from ctypes import byref, c_ulong, create_string_buffer, windll  # type: ignore[attr-defined]
except ImportError:
    pass


if TYPE_CHECKING:
    from streamlink.utils.named_pipe import NamedPipeBase


GENERIC_READ = 0x80000000
OPEN_EXISTING = 3


class ReadNamedPipeThread(threading.Thread):
    def __init__(self, pipe: NamedPipeBase):
        super().__init__(daemon=True)
        self.path = pipe.path
        self.error = None
        self.data = b""
        self.done = threading.Event()

    def run(self):
        try:
            self.read()
        except OSError as err:  # pragma: no cover
            self.error = err
        self.done.set()

    def read(self):
        raise NotImplementedError


class ReadNamedPipeThreadPosix(ReadNamedPipeThread):
    def read(self):
        with self.path.open("rb") as file:
            while True:
                data = file.read(-1)
                if len(data) == 0:
                    break
                self.data += data


class ReadNamedPipeThreadWindows(ReadNamedPipeThread):
    def read(self):
        handle = windll.kernel32.CreateFileW(str(self.path), GENERIC_READ, 0, None, OPEN_EXISTING, 0, None)
        try:
            while True:
                data = create_string_buffer(NamedPipeWindows.bufsize)
                read = c_ulong(0)
                if not windll.kernel32.ReadFile(handle, data, NamedPipeWindows.bufsize, byref(read), None):  # pragma: no cover
                    raise OSError(f"Failed reading pipe: {windll.kernel32.GetLastError()}")
                self.data += data.value
                if read.value != len(data.value):
                    break
        finally:
            windll.kernel32.CloseHandle(handle)


class TestNamedPipe:
    def test_name(self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture):
        caplog.set_level(1, "streamlink")
        monkeypatch.setattr("streamlink.utils.named_pipe._id", 0)
        monkeypatch.setattr("streamlink.utils.named_pipe.os.getpid", Mock(return_value=12345))
        monkeypatch.setattr("streamlink.utils.named_pipe.random.randint", Mock(return_value=67890))
        monkeypatch.setattr("streamlink.utils.named_pipe.NamedPipe._create", Mock(return_value=None))

        NamedPipe()
        NamedPipe()

        assert [(record.name, record.levelname, record.message) for record in caplog.records] == [
            ("streamlink.utils.named_pipe", "info", "Creating pipe streamlinkpipe-12345-1-67890"),
            ("streamlink.utils.named_pipe", "info", "Creating pipe streamlinkpipe-12345-2-67890"),
        ]


@pytest.mark.posix_only()
class TestNamedPipePosix:
    @pytest.fixture()
    def pipe(self):
        with closing(NamedPipePosix()) as pipe:
            yield pipe

    def test_export(self):
        assert NamedPipe is NamedPipePosix

    def test_create(self, monkeypatch: pytest.MonkeyPatch):
        mock_mkfifo = Mock(side_effect=OSError)
        monkeypatch.setattr("streamlink.utils.named_pipe.os.mkfifo", mock_mkfifo)
        with pytest.raises(OSError):  # ruff: ignore[pytest-raises-too-broad]
            NamedPipePosix()
        assert mock_mkfifo.call_args[0][1:] == (0o660,)

    def test_close_before_open(self, pipe: NamedPipePosix):
        assert pipe.path.is_fifo()
        pipe.close()
        assert not pipe.path.is_fifo()
        # closing twice doesn't raise
        pipe.close()

    def test_close_error(self, monkeypatch: pytest.MonkeyPatch, pipe: NamedPipePosix):
        mock_fd_close = Mock(side_effect=OSError)
        mock_fd = Mock(close=mock_fd_close)
        monkeypatch.setattr("pathlib.Path.open", Mock(return_value=mock_fd))

        assert pipe.path.is_fifo()
        pipe.open()
        assert mock_fd_close.call_args_list == []

        with pytest.raises(OSError):  # ruff: ignore[pytest-raises-too-broad]
            pipe.close()
        assert mock_fd_close.call_args_list == [call()]
        assert not pipe.path.is_fifo()

    def test_write_before_open(self, pipe: NamedPipePosix):
        assert pipe.path.is_fifo()
        with pytest.raises(AttributeError):
            pipe.write(b"foo")

    def test_named_pipe(self, pipe: NamedPipePosix):
        assert pipe.path.is_fifo()
        reader = ReadNamedPipeThreadPosix(pipe)
        reader.start()
        pipe.open()
        assert pipe.write(b"foo") == 3
        assert pipe.write(b"bar") == 3
        pipe.close()
        assert not pipe.path.is_fifo()
        reader.done.wait(4)
        reader.join(1)
        assert not reader.is_alive()
        assert reader.error is None
        assert reader.data == b"foobar"

    def test_write_not_buffered(self, pipe: NamedPipePosix):
        received = []
        opened = threading.Event()
        got_data = threading.Event()

        def read():
            fd = os.open(pipe.path, os.O_RDONLY)
            opened.set()
            try:
                while data := os.read(fd, 65536):
                    received.append(data)
                    got_data.set()
            finally:
                os.close(fd)

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        pipe.open()
        opened.wait(4)
        # less than any write buffer size: must reach the reader without closing the pipe
        assert pipe.write(b"foo") == 3
        assert got_data.wait(4)
        assert b"".join(received) == b"foo"
        pipe.close()
        reader.join(4)
        assert not reader.is_alive()


@pytest.mark.windows_only()
class TestNamedPipeWindows:
    def test_export(self):
        assert NamedPipe is NamedPipeWindows

    def test_create(self, monkeypatch: pytest.MonkeyPatch):
        mock_kernel32 = Mock()
        mock_kernel32.CreateNamedPipeW.return_value = NamedPipeWindows.INVALID_HANDLE_VALUE
        mock_kernel32.GetLastError.return_value = 12345
        monkeypatch.setattr("streamlink.utils.named_pipe.windll.kernel32", mock_kernel32)

        with pytest.raises(OSError, match=r"^Named pipe error code 0x00003039$"):
            NamedPipeWindows()

        assert mock_kernel32.CreateNamedPipeW.call_args[0][1:] == (
            0x00000002,
            0x00000000,
            255,
            8192,
            8192,
            0,
            None,
        )

    def test_close_before_open(self):
        pipe = NamedPipeWindows()
        handle = windll.kernel32.CreateFileW(str(pipe.path), GENERIC_READ, 0, None, OPEN_EXISTING, 0, None)
        assert handle != NamedPipeWindows.INVALID_HANDLE_VALUE
        windll.kernel32.CloseHandle(handle)
        pipe.close()
        handle = windll.kernel32.CreateFileW(str(pipe.path), GENERIC_READ, 0, None, OPEN_EXISTING, 0, None)
        assert handle == NamedPipeWindows.INVALID_HANDLE_VALUE
        # closing twice doesn't raise
        pipe.close()

    @pytest.mark.parametrize("method", ["DisconnectNamedPipe", "CloseHandle"])
    def test_close_error(self, monkeypatch: pytest.MonkeyPatch, method: str):
        mock_method = Mock(side_effect=OSError)
        mock_kernel32 = Mock(**{method: mock_method})
        monkeypatch.setattr("streamlink.utils.named_pipe.windll.kernel32", mock_kernel32)

        pipe = NamedPipeWindows()
        mock_pipe = pipe.pipe
        assert mock_pipe is not None
        pipe.open()
        assert mock_method.call_args_list == []

        with pytest.raises(OSError):  # ruff: ignore[pytest-raises-too-broad]
            pipe.close()
        assert mock_method.call_args_list == [call(mock_pipe)]
        assert pipe.pipe is None

    def test_named_pipe(self):
        pipe = NamedPipeWindows()
        reader = ReadNamedPipeThreadWindows(pipe)
        reader.start()
        pipe.open()
        assert pipe.write(b"foo") == 3
        assert pipe.write(b"bar") == 3
        assert pipe.write(b"\x00") == 1
        reader.done.wait(4)
        reader.join(1)
        assert not reader.is_alive()
        assert reader.error is None
        assert reader.data == b"foobar"
        pipe.close()
