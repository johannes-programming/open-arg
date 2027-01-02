"""Provide the TOML sorting command-line entry point."""

from __future__ import annotations

__all__: list[str] = ["main"]


import logging
from typing import TYPE_CHECKING, Any

from .parse_args import parse_args
from .run import run

if TYPE_CHECKING:
    import argparse
    from collections import abc


def main(args: abc.Iterable[str] | None = None) -> int:
    """Run the TOML sorting command-line interface."""
    kwargs: dict[str, Any]
    space: argparse.Namespace
    targets: abc.Sequence[str]
    try:
        space = parse_args(args)
        kwargs = vars(space)
        targets = kwargs.pop("targets")
        run(*targets, **kwargs)
    except SystemExit as exit:
        if isinstance(exit.code, int):
            return int(exit.code)
        else:
            return int(bool(exit.code))
    except BaseException as exc:
        logging.exception(exc)
        return 1
    else:
        return 0
