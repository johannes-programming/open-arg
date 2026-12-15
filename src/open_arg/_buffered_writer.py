"""..."""

from __future__ import annotations

__all__: list[str] = ["_buffered_writer"]

import contextlib
import io
from typing import (
    IO,
    TYPE_CHECKING,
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

    def __init__(
        self: Self,
        /,
        writer: TextIO | IO[bytes],
        mode: str,
    ) -> None:
        super().__init__()
        self._writer = writer
        self.name = "-"
        self._mode = mode

    def _check(self: Self, /) -> None:
        if self.closed:
            raise ValueError("I/O operation on closed file")

    @property
    def closefd(self: Self, /) -> bool:
        # The simulation owns its own layer, not the borrowed endpoints.
        return True

    def fileno(self: Self, /) -> int:
        self._check()
        raise io.UnsupportedOperation("fileno")

    def flush(self: Self, /) -> None:
        self._check()
        self._writer.flush()

    def isatty(self: Self, /) -> bool:
        self._check()
        return bool(self._writer.isatty())

    @property
    def mode(self: Self, /) -> str:
        return self._mode

    def readable(self: Self, /) -> bool:
        self._check()
        return False

    def readinto(self: Self, /, b: Buffer) -> int | None:
        self._check()
        raise io.UnsupportedOperation("read")

    def seek(
        self: Self,
        /,
        offset: SupportsIndex,
        whence: int = io.SEEK_SET,
    ) -> int:
        self._check()
        return self._writer.seek(offset, whence)  # type: ignore[arg-type]

    def seekable(self: Self, /) -> bool:
        self._check()
        return self._writer.seekable()

    def tell(self: Self, /) -> int:
        self._check()
        return self._writer.tell()

    def truncate(self: Self, /, size: SupportsIndex | None = None) -> int:
        self._check()
        return self._writer.truncate(size)  # type: ignore[arg-type]

    def writable(self: Self, /) -> bool:
        self._check()
        return True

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


@contextlib.contextmanager
def _buffered_writer(
    *,
    stdout: TextIO | None,
    raw_mode: str,
    buffering: int,
) -> abc.Iterator[TextIO | IO[bytes]]:
    raw: _Raw
    size: int
    stream: io.BufferedWriter
    writer: TextIO | IO[bytes] | None
    if stdout is None:
        raise io.UnsupportedOperation("File or stream is not writable.")
    if isinstance(stdout, (io.RawIOBase, io.BufferedIOBase)):
        writer = stdout
    else:
        writer = getattr(stdout, "buffer", None)
        if writer is None:
            writer = stdout
    size = buffering if buffering > 1 else io.DEFAULT_BUFFER_SIZE
    del stdout
    raw = _Raw(writer, raw_mode)
    with io.BufferedWriter(raw, size) as stream:
        yield stream  # type: ignore[misc]
