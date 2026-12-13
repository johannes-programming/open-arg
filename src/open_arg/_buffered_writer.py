"""..."""

from __future__ import annotations

__all__: list[str] = ["_buffered_writer"]

import contextlib
import io
import os
import sys
import tempfile
from typing import (
    IO,
    TYPE_CHECKING,
    Any,
    Never,
    Self,
    SupportsIndex,
    TextIO,
)

if TYPE_CHECKING:
    from collections import abc
    from typing import Literal

    from typing_extensions import Buffer, TypeAliasType

    BufferedWriterMode = TypeAliasType(
        "BufferedWriterMode",
        Literal["ab", "ba", "bw", "bx", "wb", "xb"],
    )


def _validate(
    mode: str,
    buffering: int,
    encoding: str | None,
    errors: str | None,
    newline: str | None,
    closefd: bool,
) -> str:
    directory: str
    probe: IO[Any]
    target: str
    # Validate with open() without accessing the captured stream.
    with tempfile.TemporaryDirectory() as directory:
        target = os.path.join(directory, "-")
        with open(
            target, mode, buffering, encoding, errors, newline, closefd
        ) as probe:
            return probe.mode


def _unsupported(operation: str) -> Never:
    raise io.UnsupportedOperation(operation)


def _binary_layer(
    stream: TextIO | IO[bytes] | None,
) -> IO[bytes] | None:
    if stream is None:
        return None
    if isinstance(stream, (io.RawIOBase, io.BufferedIOBase)):
        return stream
    return getattr(stream, "buffer", None)


class _Raw(io.RawIOBase):
    """Raw interface over the captured output stream's byte layer."""

    name = "-"

    def __init__(
        self: Self,
        /,
        writer: TextIO | IO[bytes] | None,
        owner: TextIO | IO[bytes] | None,
        mode: str,
    ) -> None:
        super().__init__()
        self._writer = writer
        self._owner = owner
        self.mode = mode

    def _check(self: Self, /) -> None:
        if self.closed:
            raise ValueError("I/O operation on closed file")

    def _one(self: Self, /, operation: str) -> TextIO | IO[bytes]:
        self._check()
        if self._writer is None:
            _unsupported(operation)
        return self._writer

    def readable(self: Self, /) -> bool:
        self._check()
        return False

    def writable(self: Self, /) -> bool:
        self._check()
        return self._writer is not None

    def seekable(self: Self, /) -> bool:
        self._check()
        return self._writer is not None and self._writer.seekable()

    def readinto(self: Self, /, b: Buffer) -> int | None:
        self._check()
        _unsupported("read")

    def write(self: Self, /, b: Buffer) -> int | None:
        write: abc.Callable[[Buffer], int | None]
        writer: TextIO | IO[bytes]
        written: int | None
        writer = self._one("write")
        # A text-only writer used in binary mode must fail naturally.
        write = writer.write  # type: ignore[assignment]
        written = write(b)
        # Do not leave flushed bytes in an already-buffered output stream.
        writer.flush()
        return written

    def fileno(self: Self, /) -> int:
        return self._one("fileno").fileno()

    def tell(self: Self, /) -> int:
        return self._one("tell").tell()

    def seek(
        self: Self,
        /,
        offset: SupportsIndex,
        whence: int = io.SEEK_SET,
    ) -> int:
        return self._one("seek").seek(offset, whence)  # type: ignore[arg-type]

    def truncate(self: Self, /, size: SupportsIndex | None = None) -> int:
        return self._one("truncate").truncate(size)  # type: ignore[arg-type]

    def isatty(self: Self, /) -> bool:
        self._check()
        return self._writer is None or bool(self._writer.isatty())

    def flush(self: Self, /) -> None:
        self._check()
        if self._writer is not None:
            self._writer.flush()

    def close(self: Self, /) -> None:
        stack: contextlib.ExitStack
        if self.closed:
            return
        with contextlib.ExitStack() as stack:
            if self._owner is not None:
                stack.callback(self._owner.close)
            super().close()


@contextlib.contextmanager
def _buffered_writer(
    *,
    buffering: int,
    closefd: bool,
    encoding: str | None,
    errors: str | None,
    mode: BufferedWriterMode,
    newline: str | None,
) -> abc.Iterator[TextIO | IO[bytes]]:
    raw: _Raw
    raw_mode: str
    size: int
    stdout: TextIO
    stream: io.RawIOBase | io.BufferedWriter
    writer: TextIO | IO[bytes] | None
    # Capture stdout before validation and retain its ownership.
    stdout = sys.stdout
    raw_mode = _validate(mode, buffering, encoding, errors, newline, closefd)
    writer = _binary_layer(stdout)
    if writer is None:
        writer = stdout
    size = (
        buffering
        if buffering > 1 or buffering == 0
        else io.DEFAULT_BUFFER_SIZE
    )
    raw = _Raw(writer, stdout, raw_mode)
    stream = raw if size == 0 else io.BufferedWriter(raw, size)
    with stream:
        yield stream  # type: ignore[misc]
