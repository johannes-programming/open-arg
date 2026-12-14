"""..."""

from __future__ import annotations

__all__: list[str] = ["_text_i_o_wrapper"]

import contextlib
import io
import os
import sys
import tempfile
from typing import (
    IO,
    TYPE_CHECKING,
    Any,
    Generic,
    Never,
    Self,
    SupportsIndex,
    TextIO,
    TypeVar,
)

if TYPE_CHECKING:
    from collections import abc
    from typing import Literal

    from typing_extensions import Buffer, TypeAliasType, Writer

    TextIOWrapperMode = TypeAliasType(
        "TextIOWrapperMode",
        Literal["+a", "a+"]
        | Literal["+at", "+ta", "a+t", "at+", "t+a", "ta+"]
        | Literal["+r", "r+"]
        | Literal["+rt", "+tr", "r+t", "rt+", "t+r", "tr+"]
        | Literal["+tw", "+wt", "t+w", "tw+", "w+t", "wt+"]
        | Literal["+tx", "+xt", "t+x", "tx+", "x+t", "xt+"]
        | Literal["+w", "w+"]
        | Literal["+x", "x+"]
        | Literal["a"]
        | Literal["at", "ta"]
        | Literal["r"]
        | Literal["rt", "tr"]
        | Literal["tw", "wt"]
        | Literal["tx", "xt"]
        | Literal["w"]
        | Literal["x"],
    )


def _validate(
    mode: str,
    buffering: int,
    encoding: str | None,
    errors: str | None,
    newline: str | None,
    closefd: bool,
) -> tuple[bool, bool, str, str | None, str | None]:
    directory: str
    probe: IO[Any]
    target: str
    text: TextIO
    # Validate with open() without accessing the captured streams.
    with tempfile.TemporaryDirectory() as directory:
        target = os.path.join(directory, "-")
        if "r" in mode:
            with open(target, "wb"):
                pass
        with open(
            target, mode, buffering, encoding, errors, newline, closefd
        ) as probe:
            text = probe  # type: ignore[assignment]
            return (
                text.readable(),
                text.writable(),
                text.buffer.raw.mode,  # type: ignore[attr-defined]
                text.encoding,
                text.errors,
            )


_T = TypeVar("_T")


def _unique(first: _T | None, second: _T | None = None) -> list[_T]:
    if first is None:
        return [] if second is None else [second]
    if second is None or second is first:
        return [first]
    return [first, second]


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


_Stream = TypeVar("_Stream", bound=TextIO | IO[bytes])


class _View(io.IOBase, Generic[_Stream]):
    """Common operations on the applicable captured streams."""

    def __init__(
        self: Self,
        /,
        reader: _Stream | None,
        writer: _Stream | None,
    ) -> None:
        super().__init__()
        self._reader = reader
        self._writer = writer
        self._endpoints = _unique(reader, writer)
        self._endpoint = (
            self._endpoints[0] if len(self._endpoints) == 1 else None
        )

    def _check(self: Self, /) -> None:
        if self.closed:
            raise ValueError("I/O operation on closed file")

    def _one(self: Self, /, operation: str) -> _Stream:
        self._check()
        return self._metadata_endpoint(operation)

    def _metadata_endpoint(self: Self, /, operation: str) -> _Stream:
        # Metadata remains accessible after the simulation is closed.
        if self._endpoint is None:
            _unsupported(operation)
        return self._endpoint

    def readable(self: Self, /) -> bool:
        self._check()
        return self._reader is not None

    def writable(self: Self, /) -> bool:
        self._check()
        return self._writer is not None

    def seekable(self: Self, /) -> bool:
        self._check()
        return self._endpoint is not None and self._endpoint.seekable()

    def fileno(self: Self, /) -> int:
        self._check()
        _unsupported("fileno")

    def tell(self: Self, /) -> int:
        return self._one("tell").tell()

    def seek(
        self: Self,
        /,
        offset: SupportsIndex,
        whence: int = io.SEEK_SET,
    ) -> int:
        return self._one("seek").seek(offset, whence)  # type: ignore[arg-type]

    def isatty(self: Self, /) -> bool:
        self._check()
        return all([s.isatty() for s in self._endpoints])

    def flush(self: Self, /) -> None:
        stream: _Stream
        self._check()
        for stream in self._endpoints:
            stream.flush()


class _Raw(_View[TextIO | IO[bytes]], io.RawIOBase):
    """Raw interface over at most one captured byte stream."""

    def __init__(
        self: Self,
        /,
        reader: TextIO | IO[bytes] | None,
        writer: TextIO | IO[bytes] | None,
        mode: str,
    ) -> None:
        super().__init__(reader, writer)
        self.name = "-"
        self._mode = mode

    @property
    def mode(self: Self, /) -> str:
        return self._mode

    @property
    def closefd(self: Self, /) -> bool:
        # The simulation owns its own layer, not the borrowed endpoints.
        return True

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
            return readinto(view)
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
        write = self._writer.write  # type: ignore[assignment]
        written = write(b)
        # The outer layer controls buffering. Do not leave its flushed
        # bytes stranded in an already-buffered captured output stream.
        self._writer.flush()
        return written

    def truncate(self: Self, /, size: SupportsIndex | None = None) -> int:
        self._check()
        if self._writer is None:
            _unsupported("truncate")
        return self._writer.truncate(size)  # type: ignore[arg-type]


class _Pair(io.BufferedRWPair):
    """Buffered duplex streams without a common exposed raw file."""

    def __init__(
        self: Self,
        /,
        reader: _Raw,
        writer: _Raw,
        size: int,
        mode: str,
    ) -> None:
        super().__init__(reader, writer, size)
        self._mode = mode
        self._reader_raw = reader
        self._writer_raw = writer

    @property
    def name(self: Self, /) -> str:
        return "-"

    @property
    def mode(self: Self, /) -> str:
        return self._mode

    @property
    def raw(self: Self, /) -> Never:
        _unsupported("raw")

    def isatty(self: Self, /) -> bool:
        if self.closed:
            raise ValueError("I/O operation on closed file")
        return all([self._reader_raw.isatty(), self._writer_raw.isatty()])

    def truncate(self: Self, /, size: SupportsIndex | None = None) -> int:
        self.flush()
        return self._writer_raw.truncate(size)


def _buffered(
    reader: TextIO | IO[bytes] | None,
    writer: TextIO | IO[bytes] | None,
    size: int,
    raw_mode: str,
) -> io.BufferedIOBase:
    r: _Raw
    raw: _Raw
    w: _Raw
    if reader is not None and writer is not None and reader is not writer:
        r = _Raw(reader, None, "rb")
        w = _Raw(None, writer, "wb")
        return _Pair(r, w, size, raw_mode)
    raw = _Raw(reader, writer, raw_mode)
    if reader is not None and writer is not None:
        return io.BufferedRandom(raw, size)
    if reader is not None:
        return io.BufferedReader(raw, size)
    return io.BufferedWriter(raw, size)


class _TextView(_View[TextIO], io.TextIOBase):
    """Mode-restricted view for substituted streams exposing only text I/O."""

    def __init__(
        self: Self,
        /,
        reader: TextIO | None,
        writer: TextIO | None,
        owned: TextIO | None,
        mode: str,
    ) -> None:
        super().__init__(reader, writer)
        self.mode = mode
        self._owned = owned

    @property
    def name(self: Self, /) -> str:
        return "-"

    def _read(self: Self, /) -> TextIO:
        self._check()
        if self._reader is None:
            _unsupported("read")
        return self._reader

    def _write(self: Self, /) -> TextIO:
        self._check()
        if self._writer is None:
            _unsupported("write")
        return self._writer

    @property
    def encoding(self: Self, /) -> str | None:  # type: ignore[override]
        return self._metadata_endpoint("encoding").encoding

    @property
    def errors(self: Self, /) -> str | None:  # type: ignore[override]
        return self._metadata_endpoint("errors").errors

    @property
    def newlines(self: Self, /) -> str | tuple[str, ...] | None:  # type: ignore[override]
        return self._reader.newlines if self._reader is not None else None

    @property
    def buffer(self: Self, /) -> IO[bytes]:
        return self._metadata_endpoint("buffer").buffer

    @property
    def line_buffering(self: Self, /) -> bool:
        return getattr(
            self._metadata_endpoint("line_buffering"),
            "line_buffering",
            False,
        )

    @property
    def write_through(self: Self, /) -> bool:
        endpoint: TextIO
        value: bool
        endpoint = self._metadata_endpoint("write_through")
        try:
            value = getattr(endpoint, "write_through")
        except AttributeError:
            _unsupported("write_through")
        return value

    def read(self: Self, /, size: SupportsIndex | None = -1) -> str:
        return self._read().read(size)  # type: ignore[arg-type]

    def readline(  # type: ignore[override]
        self: Self, /, size: SupportsIndex | None = -1
    ) -> str:
        return self._read().readline(size)  # type: ignore[arg-type]

    def write(self: Self, /, s: str) -> int:
        writer: Writer[str]
        writer = self._write()
        return writer.write(s)

    def truncate(self: Self, /, size: SupportsIndex | None = None) -> int:
        return self._write().truncate(size)  # type: ignore[arg-type]

    def close(self: Self, /) -> None:
        stack: contextlib.ExitStack
        if self.closed:
            return
        with contextlib.ExitStack() as stack:
            if self._owned is not None:
                stack.callback(self._owned.close)
            super().close()


@contextlib.contextmanager
def _text_i_o_wrapper(
    *,
    buffering: int,
    closefd: bool,
    encoding: str | None,
    errors: str | None,
    mode: TextIOWrapperMode,
    newline: str | None,
) -> abc.Iterator[TextIO | IO[bytes]]:
    buffer: io.BufferedIOBase
    construction: contextlib.ExitStack
    encoding_: str | None
    errors_: str | None
    owned: TextIO | None
    r: TextIO | None
    raw_mode: str
    reader: TextIO | IO[bytes] | None
    reading: bool
    size: int
    stdin: TextIO | None
    stdout: TextIO | None
    stream: TextIO | IO[bytes]
    w: TextIO | None
    writer: TextIO | IO[bytes] | None
    writing: bool
    # Capture before validation.
    stdin, stdout = sys.stdin, sys.stdout
    reading, writing, raw_mode, encoding_, errors_ = _validate(
        mode, buffering, encoding, errors, newline, closefd
    )
    stdin = stdin if reading else None
    stdout = stdout if writing else None
    reader = _binary_layer(stdin)
    writer = _binary_layer(stdout)
    size = buffering if buffering > 1 else io.DEFAULT_BUFFER_SIZE

    with contextlib.ExitStack() as construction:
        # A substituted stream may offer only text I/O. Preserve its own
        # text configuration, wrapping only the available byte layers.
        if (reading and reader is None) or (writing and writer is None):
            owned = None
            r = stdin if reader is None else None
            w = stdout if writer is None else None
            if reader is not None:
                r = io.TextIOWrapper(  # type: ignore[type-var]
                    _buffered(reader, None, size, "rb"),
                    encoding=encoding_,
                    errors=errors_,
                    newline=newline,
                )
                owned = r
                construction.callback(r.close)
            elif writer is not None:
                w = io.TextIOWrapper(  # type: ignore[type-var]
                    _buffered(None, writer, size, "wb"),
                    encoding=encoding_,
                    errors=errors_,
                    newline=newline,
                    line_buffering=buffering == 1
                    or (buffering < 0 and writer.isatty()),
                )
                owned = w
                construction.callback(w.close)
            stream = _TextView(r, w, owned, mode)  # type: ignore[assignment]
        else:
            buffer = _buffered(reader, writer, size, raw_mode)
            construction.callback(buffer.close)
            stream = io.TextIOWrapper(  # type: ignore[type-var]
                buffer,
                encoding=encoding_,
                errors=errors_,
                newline=newline,
                line_buffering=buffering == 1
                or (buffering < 0 and buffer.isatty()),
            )
            stream.mode = mode  # type: ignore[misc]
        construction.pop_all()
    del stdin, stdout
    with stream:
        yield stream
