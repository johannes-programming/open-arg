"""Context-managed open() with '-' denoting the captured standard streams."""

from __future__ import annotations

__all__: list[str] = ["open_arg"]

import contextlib
import io
import operator
import os
import sys
import tempfile
from typing import (
    IO,
    TYPE_CHECKING,
    Never,
    Self,
    SupportsIndex,
    TextIO,
    TypeVar,
    overload,
)

if TYPE_CHECKING:
    from collections import abc
    from typing import Literal

    from typing_extensions import Buffer, TypeAliasType, Writer

    BufferedRandomMode = TypeAliasType(
        "BufferedRandomMode",
        Literal["+ab", "+ba", "a+b", "ab+", "b+a", "ba+"]
        | Literal["+br", "+rb", "b+r", "br+", "r+b", "rb+"]
        | Literal["+bw", "+wb", "b+w", "bw+", "w+b", "wb+"]
        | Literal["+bx", "+xb", "b+x", "bx+", "x+b", "xb+"],
    )
    BufferedReaderMode = TypeAliasType(
        "BufferedReaderMode",
        Literal["br", "rb"],
    )
    BufferedWriterMode = TypeAliasType(
        "BufferedWriterMode",
        Literal["ab", "ba", "bw", "bx", "wb", "xb"],
    )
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
    RawIOBaseMode = TypeAliasType(
        "NoBufferingMode",
        Literal["+ab", "+ba", "a+b", "ab+", "b+a", "ba+"]
        | Literal["+br", "+rb", "b+r", "br+", "r+b", "rb+"]
        | Literal["+bw", "+wb", "b+w", "bw+", "w+b", "wb+"]
        | Literal["+bx", "+xb", "b+x", "bx+", "x+b", "xb+"]
        | Literal["ab", "ba"]
        | Literal["br", "rb"]
        | Literal["bw", "wb"]
        | Literal["bx", "xb"],
    )


@overload
@contextlib.contextmanager
def open_arg(
    file: str | bytes | os.PathLike[str] | os.PathLike[bytes] | SupportsIndex,
    mode: TextIOWrapperMode = "r",
    buffering: SupportsIndex = -1,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
    closefd: bool = True,
    opener: abc.Callable[[str, int], int] | None = None,
) -> abc.Iterator[TextIO]:
    "..."


@overload
@contextlib.contextmanager
def open_arg(
    file: str | bytes | os.PathLike[str] | os.PathLike[bytes] | SupportsIndex,
    mode: BufferedRandomMode | BufferedReaderMode | BufferedWriterMode,
    buffering: SupportsIndex = -1,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
    closefd: bool = True,
    opener: abc.Callable[[str, int], int] | None = None,
) -> abc.Iterator[IO[bytes]]:
    "..."


@overload
@contextlib.contextmanager
def open_arg(
    file: str | bytes | os.PathLike[str] | os.PathLike[bytes] | SupportsIndex,
    mode: str = "r",
    buffering: SupportsIndex = -1,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
    closefd: bool = True,
    opener: abc.Callable[[str, int], int] | None = None,
) -> abc.Iterator[TextIO | IO[bytes]]:
    "..."


@contextlib.contextmanager
def open_arg(
    file: str | bytes | os.PathLike[str] | os.PathLike[bytes] | SupportsIndex,
    mode: str = "r",
    buffering: SupportsIndex = -1,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
    closefd: bool = True,
    opener: abc.Callable[[str, int], int] | None = None,
) -> abc.Iterator[TextIO | IO[bytes]]:
    "..."
    file_: int | str
    sim: TextIO | IO[bytes]
    stream: TextIO | IO[bytes]
    if isinstance(file, SupportsIndex):
        file_ = operator.index(file)
    else:
        file_ = os.fsdecode(file)
    if file_ == "-":
        with _simulate(
            mode=mode,
            buffering=buffering,
            encoding=encoding,
            errors=errors,
            newline=newline,
            closefd=closefd,
        ) as sim:
            yield sim
    else:
        with open(  # type: ignore[call-overload, misc]
            file=file_,
            mode=mode,
            buffering=buffering,
            encoding=encoding,
            errors=errors,
            newline=newline,
            closefd=closefd,
            opener=opener,
        ) as stream:
            yield stream


def _validate(
    mode: str,
    buffering: int,
    encoding: str | None,
    errors: str | None,
    newline: str | None,
    closefd: bool,
) -> tuple[bool, bool, bool, str, str | None, str | None]:
    binary: bool
    directory: str
    encoding_: str | None
    errors_: str | None
    layer: IO[bytes]
    probe: TextIO | IO[bytes]
    raw: IO[bytes]
    target: str
    text: TextIO
    # A private temporary directory isolates the argument-validation target.
    # No access to the assumed file '-' or to its external connections occurs.
    with tempfile.TemporaryDirectory() as directory:
        target = os.path.join(directory, "-")
        if "r" in mode:
            with open(target, "wb"):
                pass
        with open(
            target,
            mode,
            buffering,
            encoding,
            errors,
            newline,
            closefd,
        ) as probe:
            binary = "b" in mode
            # The validated mode determines the result type of open().
            if binary:
                layer = probe  # type: ignore[assignment]
                encoding_ = None
                errors_ = None
            else:
                text = probe  # type: ignore[assignment]
                layer = text.buffer
                encoding_ = text.encoding
                errors_ = text.errors
            raw = layer if isinstance(layer, io.RawIOBase) else layer.raw  # type: ignore[attr-defined]
            return (
                probe.readable(),
                probe.writable(),
                binary,
                raw.mode,
                encoding_,
                errors_,
            )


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


class _Pair(io.BufferedRWPair):
    """Buffered duplex streams without a common exposed raw file."""

    name = "-"

    def __init__(
        self: Self,
        /,
        reader: _Raw,
        writer: _Raw,
        size: int,
        mode: str,
    ) -> None:
        super().__init__(reader, writer, size)
        self.mode = mode
        self._reader_raw = reader
        self._writer_raw = writer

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
    reader_owner: TextIO | IO[bytes] | None,
    writer_owner: TextIO | IO[bytes] | None,
    size: int,
    raw_mode: str,
) -> io.RawIOBase | io.BufferedIOBase:
    r: _Raw
    raw: _Raw
    w: _Raw
    if reader is not None and writer is not None and reader is not writer:
        if size == 0:
            return _Raw(
                reader, writer, _unique(reader_owner, writer_owner), raw_mode
            )
        r = _Raw(reader, None, _unique(reader_owner), "rb")
        w = _Raw(None, writer, _unique(writer_owner), "wb")
        return _Pair(r, w, size, raw_mode)
    raw = _Raw(reader, writer, _unique(reader_owner, writer_owner), raw_mode)
    if size == 0:
        return raw
    if reader is not None and writer is not None:
        return io.BufferedRandom(raw, size)
    if reader is not None:
        return io.BufferedReader(raw, size)
    return io.BufferedWriter(raw, size)


class _TextView(io.TextIOBase):
    """Mode-restricted view for substituted streams exposing only text I/O."""

    name = "-"

    def __init__(
        self: Self,
        /,
        reader: TextIO | None,
        writer: TextIO | None,
        mode: str,
    ) -> None:
        super().__init__()
        self._reader = reader
        self._writer = writer
        self.mode = mode

    def _check(self: Self, /) -> None:
        if self.closed:
            raise ValueError("I/O operation on closed file")

    def _one(self: Self, /, operation: str) -> TextIO:
        endpoints: list[TextIO]
        self._check()
        endpoints = _unique(self._reader, self._writer)
        if len(endpoints) != 1:
            _unsupported(operation)
        return endpoints[0]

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
        return self._one("encoding").encoding

    @property
    def errors(self: Self, /) -> str | None:  # type: ignore[override]
        return self._one("errors").errors

    @property
    def newlines(self: Self, /) -> str | tuple[str, ...] | None:  # type: ignore[override]
        return self._read().newlines if self._reader is not None else None

    @property
    def buffer(self: Self, /) -> IO[bytes]:
        return self._one("buffer").buffer

    @property
    def line_buffering(self: Self, /) -> bool:
        return getattr(self._one("line_buffering"), "line_buffering", False)

    def readable(self: Self, /) -> bool:
        self._check()
        return self._reader is not None

    def writable(self: Self, /) -> bool:
        self._check()
        return self._writer is not None

    def seekable(self: Self, /) -> bool:
        endpoints: list[TextIO]
        self._check()
        endpoints = _unique(self._reader, self._writer)
        return len(endpoints) == 1 and endpoints[0].seekable()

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
        return self._write().truncate(size)  # type: ignore[arg-type]

    def fileno(self: Self, /) -> int:
        return self._one("fileno").fileno()

    def isatty(self: Self, /) -> bool:
        self._check()
        return all([s.isatty() for s in _unique(self._reader, self._writer)])

    def flush(self: Self, /) -> None:
        stream: TextIO | IO[bytes]
        self._check()
        for stream in _unique(self._reader, self._writer):
            stream.flush()

    def close(self: Self, /) -> None:
        stack: contextlib.ExitStack
        stream: TextIO | IO[bytes]
        if self.closed:
            return
        with contextlib.ExitStack() as stack:
            for stream in _unique(self._reader, self._writer):
                stack.callback(stream.close)
            super().close()


@contextlib.contextmanager
def _simulate(
    *,
    buffering: SupportsIndex,
    closefd: bool,
    encoding: str | None,
    errors: str | None,
    mode: str,
    newline: str | None,
) -> abc.Iterator[TextIO | IO[bytes]]:
    binary: bool
    buffer: io.RawIOBase | io.BufferedIOBase
    buffering_: int
    construction: contextlib.ExitStack
    encoding_: str | None
    errors_: str | None
    r: TextIO | None
    raw_mode: str
    reader: TextIO | IO[bytes] | None
    reader_owner: TextIO | None
    reading: bool
    size: int
    stdin: TextIO
    stdout: TextIO
    stream: TextIO | IO[bytes]
    w: TextIO | None
    writer: TextIO | IO[bytes] | None
    writer_owner: TextIO | None
    writing: bool
    buffering_ = operator.index(buffering)
    # Capture before validation and retain these exact owners until closing.
    stdin, stdout = sys.stdin, sys.stdout
    reading, writing, binary, raw_mode, encoding_, errors_ = _validate(
        mode,
        buffering_,
        encoding,
        errors,
        newline,
        closefd,
    )
    reader_owner = stdin if reading else None
    writer_owner = stdout if writing else None
    reader = _binary_layer(reader_owner)
    writer = _binary_layer(writer_owner)
    size = (
        buffering_
        if buffering_ > 1 or buffering_ == 0
        else io.DEFAULT_BUFFER_SIZE
    )

    # A substituted stream may offer only text I/O. In text mode its own text
    # configuration is part of the caller's compatible external circumstances.
    if not binary and (
        (reading and reader is None) or (writing and writer is None)
    ):
        with contextlib.ExitStack() as construction:
            r = reader_owner
            w = writer_owner
            if reader is not None:
                r = io.TextIOWrapper(  # type: ignore[type-var]
                    _buffered(reader, None, reader_owner, None, size, "rb"),
                    encoding=encoding_,
                    errors=errors_,
                    newline=newline,
                )
                construction.callback(r.close)
            if writer is not None:
                w = io.TextIOWrapper(  # type: ignore[type-var]
                    _buffered(None, writer, None, writer_owner, size, "wb"),
                    encoding=encoding_,
                    errors=errors_,
                    newline=newline,
                    line_buffering=buffering_ == 1
                    or (buffering_ < 0 and writer.isatty()),
                )
                construction.callback(w.close)
            stream = _TextView(r, w, mode)  # type: ignore[assignment]
            construction.pop_all()
        with stream:
            yield stream
        return

    # For binary mode a duck-typed byte stream need not expose a .buffer.
    # If it actually supplies text, byte operations naturally fail.
    reader = reader if reader is not None else reader_owner
    writer = writer if writer is not None else writer_owner
    with contextlib.ExitStack() as construction:
        buffer = _buffered(
            reader, writer, reader_owner, writer_owner, size, raw_mode
        )
        construction.callback(buffer.close)
        if binary:
            stream = buffer  # type: ignore[assignment]
        else:
            stream = io.TextIOWrapper(  # type: ignore[type-var]
                buffer,
                encoding=encoding_,
                errors=errors_,
                newline=newline,
                line_buffering=buffering_ == 1
                or (buffering_ < 0 and buffer.isatty()),
            )
            stream.mode = mode  # type: ignore[misc]
        construction.pop_all()
    with stream:
        yield stream
