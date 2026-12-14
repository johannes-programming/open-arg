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


class _Raw(io.RawIOBase):
    """Raw interface over the captured output stream's byte layer."""

    name = "-"

    def __init__(
        self: Self,
        /,
        writer: TextIO | IO[bytes],
        owner: TextIO | IO[bytes],
        mode: str,
    ) -> None:
        super().__init__()
        self._writer = writer
        self._owner = owner
        self.mode = mode

    def _check(self: Self, /) -> None:
        if self.closed:
            raise ValueError("I/O operation on closed file")

    def readable(self: Self, /) -> bool:
        self._check()
        return False

    def writable(self: Self, /) -> bool:
        self._check()
        return True

    def seekable(self: Self, /) -> bool:
        self._check()
        return self._writer.seekable()

    def readinto(self: Self, /, b: Buffer) -> int | None:
        self._check()
        raise io.UnsupportedOperation("read")

    def write(self: Self, /, b: Buffer) -> int | None:
        write: abc.Callable[[Buffer], int | None]
        written: int | None
        self._check()
        # A text-only writer used in binary mode must fail naturally.
        write = self._writer.write  # type: ignore[assignment]
        written = write(b)
        # Do not leave flushed bytes in an already-buffered output stream.
        self._writer.flush()
        return written

    def fileno(self: Self, /) -> int:
        self._check()
        return self._writer.fileno()

    def tell(self: Self, /) -> int:
        self._check()
        return self._writer.tell()

    def seek(
        self: Self,
        /,
        offset: SupportsIndex,
        whence: int = io.SEEK_SET,
    ) -> int:
        self._check()
        return self._writer.seek(offset, whence)  # type: ignore[arg-type]

    def truncate(self: Self, /, size: SupportsIndex | None = None) -> int:
        self._check()
        return self._writer.truncate(size)  # type: ignore[arg-type]

    def isatty(self: Self, /) -> bool:
        self._check()
        return bool(self._writer.isatty())

    def flush(self: Self, /) -> None:
        self._check()
        self._writer.flush()

    def close(self: Self, /) -> None:
        stack: contextlib.ExitStack
        if self.closed:
            return
        with contextlib.ExitStack() as stack:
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
    directory: str
    probe: IO[Any]
    raw: _Raw
    raw_mode: str
    size: int
    stdout: TextIO | None
    stream: io.BufferedWriter
    target: str
    writer: TextIO | IO[bytes] | None
    # Capture stdout before validation and retain its ownership.
    stdout = sys.stdout
    # Validate with open() without accessing the captured stream.
    with tempfile.TemporaryDirectory() as directory:
        target = os.path.join(directory, "-")
        with open(
            target, mode, buffering, encoding, errors, newline, closefd
        ) as probe:
            raw_mode = probe.mode
    if stdout is None:
        raise io.UnsupportedOperation("File or stream is not writable.")
    if isinstance(stdout, (io.RawIOBase, io.BufferedIOBase)):
        writer = stdout
    else:
        writer = getattr(stdout, "buffer", None)
        if writer is None:
            writer = stdout
    size = buffering if buffering > 1 else io.DEFAULT_BUFFER_SIZE
    raw = _Raw(writer, stdout, raw_mode)
    with io.BufferedWriter(raw, size) as stream:
        yield stream  # type: ignore[misc]
