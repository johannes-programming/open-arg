"""Open command-line file arguments."""

from __future__ import annotations

__all__: list[str] = ["open_arg"]

import inspect
import os
import sys
from contextlib import contextmanager
from gettext import gettext
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections import abc


@contextmanager
def open_arg(*args: Any, **kwargs: Any) -> abc.Generator[Any]:
    """Open a file or yield the corresponding standard stream for '-'."""
    bound: inspect.BoundArguments
    mode: Any
    msg: str
    stream: Any
    text: str
    bound = inspect.signature(open).bind(*args, **kwargs)
    bound.apply_defaults()
    try:
        text = os.fsdecode(bound.arguments["file"])
    except TypeError:
        text = ""
    if text != "-":
        with open(*args, **kwargs) as stream:
            yield stream
        return
    mode = bound.arguments["mode"]
    if "r" in mode:
        if "b" in mode:
            yield sys.stdin.buffer
        else:
            yield sys.stdin
    elif any(c in mode for c in "wax"):
        if "b" in mode:
            yield sys.stdout.buffer
        else:
            yield sys.stdout
    else:
        msg = gettext('argument "-" with mode %r') % mode
        raise ValueError(msg)
