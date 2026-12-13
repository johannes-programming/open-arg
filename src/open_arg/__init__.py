"""Context-managed open() with '-' denoting the captured standard streams."""

from __future__ import annotations

__all__: list[str] = ["open_arg"]

import contextlib
import operator
import os
from typing import (
    IO,
    TYPE_CHECKING,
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
    chars: set[str]
    cm: contextlib.AbstractContextManager[TextIO | IO[bytes]]
    count: int
    file_: int | str
    stream: TextIO | IO[bytes]

    if isinstance(file, SupportsIndex):
        file_ = operator.index(file)
    else:
        file_ = os.fsdecode(file)
    buffering_ = operator.index(buffering)

    if file_ != "-":
        cm = open(  # type: ignore[call-overload, misc]
            file=file_,
            mode=mode,
            buffering=buffering_,
            encoding=encoding,
            errors=errors,
            newline=newline,
            closefd=closefd,
            opener=opener,
        )
    elif mode not in MODES:
        mode.encode("utf-8")
        if "\0" in mode:
            raise ValueError("embedded null character")
        chars = set(mode)
        if chars - set("rwaxbt+") or len(chars) != len(mode):
            raise ValueError(f"invalid mode: {mode!r}")
        if "b" in chars and "t" in chars:
            raise ValueError("can't have text and binary mode at once")
        count = len(chars & set("rwax"))
        if count > 1:
            raise ValueError(
                "must have exactly one of create/read/write/append mode"
            )
        raise ValueError(
            "Must have exactly one of create/read/write/append "
            "mode and at most one plus"
        )
    elif buffering_ == 0:
        cm = _raw_i_o_base(
            encoding=encoding,
            errors=errors,
            mode=mode,
            newline=newline,
            closefd=closefd,
        )
    elif mode in BUFFERED_RANDOM_MODES:
        cm = _buffered_random(
            mode=mode,
            buffering=buffering_,
            encoding=encoding,
            errors=errors,
            newline=newline,
            closefd=closefd,
        )
    elif mode in BUFFERED_READER_MODES:
        cm = _buffered_reader(
            mode=mode,
            buffering=buffering_,
            encoding=encoding,
            errors=errors,
            newline=newline,
            closefd=closefd,
        )
    elif mode in BUFFERED_WRITER_MODES:
        cm = _buffered_writer(
            mode=mode,
            buffering=buffering_,
            encoding=encoding,
            errors=errors,
            newline=newline,
            closefd=closefd,
        )
    else:
        cm = _text_i_o_wrapper(
            mode=mode,
            buffering=buffering_,
            encoding=encoding,
            errors=errors,
            newline=newline,
            closefd=closefd,
        )
    with cm as stream:
        yield stream
