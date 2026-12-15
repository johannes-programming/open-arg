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
    Any,
    Final,
    SupportsIndex,
    TextIO,
)

from ._buffered_random import _buffered_random
from ._buffered_reader import _buffered_reader
from ._buffered_writer import _buffered_writer
from ._raw_i_o_base import _raw_i_o_base
from ._text_i_o_wrapper import _text_i_o_wrapper

if TYPE_CHECKING:
    from collections import abc


BUFFERED_RANDOM_MODES: Final[tuple[str, ...]] = (
    "+ab",
    "+ba",
    "+br",
    "+bw",
    "+bx",
    "+rb",
    "+wb",
    "+xb",
    "a+b",
    "ab+",
    "b+a",
    "b+r",
    "b+w",
    "b+x",
    "ba+",
    "br+",
    "bw+",
    "bx+",
    "r+b",
    "rb+",
    "w+b",
    "wb+",
    "x+b",
    "xb+",
)
BUFFERED_READER_MODES: Final[tuple[str, ...]] = ("br", "rb")
BUFFERED_WRITER_MODES: Final[tuple[str, ...]] = (
    "ab",
    "ba",
    "bw",
    "bx",
    "wb",
    "xb",
)
MODES: Final[tuple[str, ...]] = (
    "+a",
    "+ab",
    "+at",
    "+ba",
    "+br",
    "+bw",
    "+bx",
    "+r",
    "+rb",
    "+rt",
    "+ta",
    "+tr",
    "+tw",
    "+tx",
    "+w",
    "+wb",
    "+wt",
    "+x",
    "+xb",
    "+xt",
    "a",
    "a+",
    "a+b",
    "a+t",
    "ab",
    "ab+",
    "at",
    "at+",
    "b+a",
    "b+r",
    "b+w",
    "b+x",
    "ba",
    "ba+",
    "br",
    "br+",
    "bw",
    "bw+",
    "bx",
    "bx+",
    "r",
    "r+",
    "r+b",
    "r+t",
    "rb",
    "rb+",
    "rt",
    "rt+",
    "t+a",
    "t+r",
    "t+w",
    "t+x",
    "ta",
    "ta+",
    "tr",
    "tr+",
    "tw",
    "tw+",
    "tx",
    "tx+",
    "w",
    "w+",
    "w+b",
    "w+t",
    "wb",
    "wb+",
    "wt",
    "wt+",
    "x",
    "x+",
    "x+b",
    "x+t",
    "xb",
    "xb+",
    "xt",
    "xt+",
)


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
    buffering_: int
    cm: contextlib.AbstractContextManager[TextIO | IO[bytes]]
    directory: str
    file_: int | str
    probe: Any
    raw_mode: str
    reading: bool
    stdin: TextIO | None
    stdout: TextIO | None
    stream: TextIO | IO[bytes]
    target: str
    writing: bool

    if isinstance(file, SupportsIndex):
        file_ = operator.index(file)
    else:
        file_ = os.fsdecode(file)

    if file_ != "-":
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
        return

    # Capture the streams before validating the simulation arguments.
    stdin, stdout = sys.stdin, sys.stdout
    buffering_ = operator.index(buffering)
    with tempfile.TemporaryDirectory() as directory:
        target = os.path.join(directory, "-")
        if "r" in mode:
            with open(target, "wb"):
                pass
        with open(
            target, mode, buffering_, encoding, errors, newline, closefd
        ) as probe:
            reading, writing = probe.readable(), probe.writable()
            if isinstance(probe, io.TextIOWrapper):
                raw_mode = probe.buffer.raw.mode  # type: ignore[attr-defined]
                encoding, errors = probe.encoding, probe.errors
            else:
                raw_mode = probe.mode

    if buffering_ == 0:
        cm = _raw_i_o_base(
            stdin=stdin if reading else None,
            stdout=stdout if writing else None,
            raw_mode=raw_mode,
        )
    elif mode in BUFFERED_RANDOM_MODES:
        cm = _buffered_random(
            stdin=stdin,
            stdout=stdout,
            raw_mode=raw_mode,
            buffering=buffering_,
        )
    elif mode in BUFFERED_READER_MODES:
        cm = _buffered_reader(
            stdin=stdin,
            raw_mode=raw_mode,
            buffering=buffering_,
        )
    elif mode in BUFFERED_WRITER_MODES:
        cm = _buffered_writer(
            stdout=stdout,
            raw_mode=raw_mode,
            buffering=buffering_,
        )
    else:
        cm = _text_i_o_wrapper(
            stdin=stdin if reading else None,
            stdout=stdout if writing else None,
            reading=reading,
            writing=writing,
            raw_mode=raw_mode,
            mode=mode,
            buffering=buffering_,
            encoding=encoding,
            errors=errors,
            newline=newline,
        )
    del stdin, stdout
    with cm as stream:
        yield stream
