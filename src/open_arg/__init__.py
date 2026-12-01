from __future__ import annotations

__all__: list[str] = ["open_arg"]

import inspect
import sys
from contextlib import contextmanager
from gettext import gettext
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any


@contextmanager
def open_arg(*args: Any, **kwargs: Any) -> Any:
    bound: inspect.BoundArguments
    file: Any
    mode: Any
    msg: str
    stream: Any
    bound = inspect.signature(open).bind(*args, **kwargs)
    bound.apply_defaults()
    file = bound.arguments["file"]
    if file != "-":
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
