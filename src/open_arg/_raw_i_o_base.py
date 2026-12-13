"""..."""

from __future__ import annotations

__all__: list[str] = ["_raw_i_o_base"]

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
    TypeVar,
)

if TYPE_CHECKING:
    from collections import abc
    from typing import Literal

    from typing_extensions import Buffer, TypeAliasType

    # RawIOBaseMode = TypeAliasType(
    #    "RawIOBaseMode",
    #    Literal["+ab", "+ba", "a+b", "ab+", "b+a", "ba+"]
    #    | Literal["+br", "+rb", "b+r", "br+", "r+b", "rb+"]
    #    | Literal["+bw", "+wb", "b+w", "bw+", "w+b", "wb+"]
    #    | Literal["+bx", "+xb", "b+x", "bx+", "x+b", "xb+"]
    #    | Literal["ab", "ba"]
    #    | Literal["br", "rb"]
    #    | Literal["bw", "wb"]
    #    | Literal["bx", "xb"],
    # )
    Mode = TypeAliasType(
        "Mode",
        Literal["+a", "a+"]
        | Literal["+ab", "+ba", "a+b", "ab+", "b+a", "ba+"]
        | Literal["+at", "+ta", "a+t", "at+", "t+a", "ta+"]
        | Literal["+br", "+rb", "b+r", "br+", "r+b", "rb+"]
        | Literal["+bw", "+wb", "b+w", "bw+", "w+b", "wb+"]
        | Literal["+bx", "+xb", "b+x", "bx+", "x+b", "xb+"]
        | Literal["+r", "r+"]
        | Literal["+rt", "+tr", "r+t", "rt+", "t+r", "tr+"]
        | Literal["+tw", "+wt", "t+w", "tw+", "w+t", "wt+"]
        | Literal["+tx", "+xt", "t+x", "tx+", "x+t", "xt+"]
        | Literal["+w", "w+"]
        | Literal["+x", "x+"]
        | Literal["a"]
        | Literal["ab", "ba"]
        | Literal["at", "ta"]
        | Literal["br", "rb"]
        | Literal["bw", "wb"]
        | Literal["bx", "xb"]
        | Literal["r"]
        | Literal["rt", "tr"]
        | Literal["tw", "wt"]
        | Literal["tx", "xt"]
        | Literal["w"]
        | Literal["x"],
    )


def _validate(
    mode: str,
    encoding: str | None,
    errors: str | None,
    newline: str | None,
    closefd: bool,
) -> tuple[bool, bool, str]:
    directory: str
    probe: IO[Any]
    target: str
    # Validate with open() without accessing the captured streams.
    with tempfile.TemporaryDirectory() as directory:
        target = os.path.join(directory, "-")
        if "r" in mode:
            with open(target, "wb"):
                pass
        with open(
            target, mode, 0, encoding, errors, newline, closefd
        ) as probe:
            return probe.readable(), probe.writable(), probe.mode


_T = TypeVar("_T")


def _unique(
    *objects: _T | None,
) -> list[_T]:
    obj: _T | None
    result: list[_T]
    result = []
    for obj in objects:
        if obj is not None and not any(obj is x for x in result):
            result.append(obj)
    return result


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
    """Raw interface over the applicable captured byte streams.

    Owners are the original captured objects, not just their byte layers.
    Distinct endpoints have no single exposed descriptor or position.
    """

    name = "-"

    def __init__(
        self: Self,
        /,
        reader: TextIO | IO[bytes] | None,
        writer: TextIO | IO[bytes] | None,
        owners: list[TextIO | IO[bytes]],
        mode: str,
    ) -> None:
        super().__init__()
        self._reader = reader
        self._writer = writer
        self._owners = owners
        self.mode = mode

    def _check(self: Self, /) -> None:
        if self.closed:
            raise ValueError("I/O operation on closed file")

    def _one(self: Self, /, operation: str) -> TextIO | IO[bytes]:
        endpoints: list[TextIO | IO[bytes]]
        self._check()
        endpoints = _unique(self._reader, self._writer)
        if len(endpoints) != 1:
            _unsupported(operation)
        return endpoints[0]

    def readable(self: Self, /) -> bool:
        self._check()
        return self._reader is not None

    def writable(self: Self, /) -> bool:
        self._check()
        return self._writer is not None

    def seekable(self: Self, /) -> bool:
        endpoints: list[TextIO | IO[bytes]]
        self._check()
        endpoints = _unique(self._reader, self._writer)
        return len(endpoints) == 1 and endpoints[0].seekable()

    def readinto(self: Self, /, b: Buffer) -> int | None:
        data: bytes | None
        readinto: abc.Callable[[memoryview], int | None] | None
        view: memoryview
        self._check()
        if self._reader is None:
            _unsupported("read")
        view = memoryview(b).cast("B")
        readinto = getattr(self._reader, "readinto1", None)
        if readinto is None:
            readinto = getattr(self._reader, "readinto", None)
        if readinto is not None:
            return readinto(view)  # type: ignore[no-any-return]
        # A text-only reader used in binary mode must fail naturally.
        data = self._reader.read(len(view))  # type: ignore[assignment]
        if data is None:
            return None
        view[: len(data)] = data
        return len(data)

    def write(self: Self, /, b: Buffer) -> int | None:
        write: abc.Callable[[Buffer], int | None]
        written: int | None
        self._check()
        if self._writer is None:
            _unsupported("write")
        # A text-only writer used in binary mode must fail naturally.
        write = self._writer.write  # type: ignore[assignment]
        written = write(b)
        # The outer layer controls buffering. Do not leave its flushed
        # bytes stranded in an already-buffered captured output stream.
        self._writer.flush()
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
        self._check()
        if self._writer is None:
            _unsupported("truncate")
        return self._writer.truncate(size)  # type: ignore[arg-type]

    def isatty(self: Self, /) -> bool:
        endpoints: list[TextIO | IO[bytes]]
        self._check()
        endpoints = _unique(self._reader, self._writer)
        return all([s.isatty() for s in endpoints])

    def flush(self: Self, /) -> None:
        endpoints: list[TextIO | IO[bytes]]
        stream: TextIO | IO[bytes]
        self._check()
        endpoints = _unique(self._reader, self._writer)
        for stream in endpoints:
            stream.flush()

    def close(self: Self, /) -> None:
        owner: TextIO | IO[bytes]
        stack: contextlib.ExitStack
        if self.closed:
            return
        with contextlib.ExitStack() as stack:
            for owner in self._owners:
                stack.callback(owner.close)
            super().close()


@contextlib.contextmanager
def _raw_i_o_base(
    *,
    closefd: bool,
    encoding: str | None,
    errors: str | None,
    mode: Mode,
    newline: str | None,
) -> abc.Iterator[TextIO | IO[bytes]]:
    raw_mode: str
    reader: TextIO | IO[bytes] | None
    reader_owner: TextIO | None
    reading: bool
    stdin: TextIO
    stdout: TextIO
    stream: Any
    writer: TextIO | IO[bytes] | None
    writer_owner: TextIO | None
    writing: bool
    # Capture before validation and retain these exact owners until closing.
    stdin, stdout = sys.stdin, sys.stdout
    reading, writing, raw_mode = _validate(
        mode, encoding, errors, newline, closefd
    )
    reader_owner = stdin if reading else None
    writer_owner = stdout if writing else None
    reader = _binary_layer(reader_owner)
    writer = _binary_layer(writer_owner)
    # Fall back to duck-typed streams that do not expose a byte layer.
    reader = reader if reader is not None else reader_owner
    writer = writer if writer is not None else writer_owner
    with _Raw(
        reader, writer, _unique(reader_owner, writer_owner), raw_mode
    ) as stream:
        yield stream
