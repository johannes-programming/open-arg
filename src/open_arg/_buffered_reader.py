"""..."""

from __future__ import annotations

__all__: list[str] = ["_buffered_reader"]

import contextlib
import io
import os
import sys
from typing import (
    IO,
    TYPE_CHECKING,
    Any,
    Self,
    SupportsIndex,
    TextIO,
)

if TYPE_CHECKING:
    from collections import abc
    from typing import Literal

    from typing_extensions import Buffer, TypeAliasType

    BufferedReaderMode = TypeAliasType(
        "BufferedReaderMode",
        Literal["br", "rb"],
    )


class _Raw(io.RawIOBase):
    """Raw interface over the captured input stream's byte layer."""

    name = "-"

    def __init__(
        self: Self,
        /,
        reader: TextIO | IO[bytes],
        owner: TextIO | IO[bytes],
        mode: str,
    ) -> None:
        super().__init__()
        self._reader = reader
        self._owner = owner
        self.mode = mode

    def _check(self: Self, /) -> None:
        if self.closed:
            raise ValueError("I/O operation on closed file")

    def readable(self: Self, /) -> bool:
        self._check()
        return True

    def writable(self: Self, /) -> bool:
        self._check()
        return False

    def seekable(self: Self, /) -> bool:
        self._check()
        return self._reader.seekable()

    def readinto(self: Self, /, b: Buffer) -> int | None:
        data: bytes | None
        readinto: abc.Callable[[memoryview], int | None] | None
        view: memoryview
        self._check()
        view = memoryview(b).cast("B")
        readinto = getattr(self._reader, "readinto1", None)
        if readinto is None:
            readinto = getattr(self._reader, "readinto", None)
        if readinto is not None:
            return readinto(view)
        # A text-only reader used in binary mode must fail naturally.
        data = self._reader.read(len(view))  # type: ignore[assignment]
        if data is None:
            return None
        view[: len(data)] = data
        return len(data)

    def write(self: Self, /, b: Buffer) -> int | None:
        self._check()
        raise io.UnsupportedOperation("write")

    def fileno(self: Self, /) -> int:
        self._check()
        return self._reader.fileno()

    def tell(self: Self, /) -> int:
        self._check()
        return self._reader.tell()

    def seek(
        self: Self,
        /,
        offset: SupportsIndex,
        whence: int = io.SEEK_SET,
    ) -> int:
        self._check()
        return self._reader.seek(offset, whence)  # type: ignore[arg-type]

    def truncate(self: Self, /, size: SupportsIndex | None = None) -> int:
        self._check()
        raise io.UnsupportedOperation("truncate")

    def isatty(self: Self, /) -> bool:
        self._check()
        return bool(self._reader.isatty())

    def flush(self: Self, /) -> None:
        self._check()
        self._reader.flush()

    def close(self: Self, /) -> None:
        stack: contextlib.ExitStack
        if self.closed:
            return
        with contextlib.ExitStack() as stack:
            stack.callback(self._owner.close)
            super().close()


@contextlib.contextmanager
def _buffered_reader(
    *,
    buffering: int,
    closefd: bool,
    encoding: str | None,
    errors: str | None,
    mode: BufferedReaderMode,
    newline: str | None,
) -> abc.Iterator[io.BufferedReader]:
    probe: IO[Any]
    raw: _Raw
    raw_mode: str
    reader: TextIO | IO[bytes] | None
    size: int
    stdin: TextIO
    stream: io.BufferedReader
    # Capture stdin before validation and retain its ownership.
    stdin = sys.stdin
    with open(
        os.devnull, mode, buffering, encoding, errors, newline, closefd
    ) as probe:
        raw_mode = probe.mode
    if isinstance(stdin, (io.RawIOBase, io.BufferedIOBase)):
        reader = stdin
    else:
        reader = getattr(stdin, "buffer", None)
        if reader is None:
            reader = stdin
    if reader is None:
        # Preserve the original failure when stdin is unavailable.
        raise io.UnsupportedOperation("File or stream is not writable.")
    size = buffering if buffering > 1 else io.DEFAULT_BUFFER_SIZE
    raw = _Raw(reader, stdin, raw_mode)
    with io.BufferedReader(raw, size) as stream:
        yield stream
