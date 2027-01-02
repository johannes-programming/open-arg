"""Retrieve values from TOML files."""

from __future__ import annotations

__all__: list[str] = ["main", "parse_args", "run"]

import argparse
import logging
import tomllib
from copy import deepcopy
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import tomli_w
from wcmatch import glob

if TYPE_CHECKING:
    import io
    from collections import abc


def load(file: str) -> dict[str, Any]:
    """..."""
    instream: io.BufferedReader
    with open(file, "rb") as instream:
        return tomllib.load(instream, parse_float=Decimal)


def main(args: abc.Iterable[str] | None = None) -> int:
    """Run the TOML retrieval command-line interface."""
    kwargs: dict[str, Any]
    targets: abc.Iterable[str]
    try:
        kwargs = vars(parse_args(args))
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


def parse_args(args: abc.Iterable[str] | None = None) -> argparse.Namespace:
    """Parse TOML retrieval command-line arguments."""
    parser: argparse.ArgumentParser
    parser = argparse.ArgumentParser(
        add_help=False,
        description="Update TOML.",
        fromfile_prefix_chars="@",
        prog="update",
    )
    parser.add_argument(
        "--after",
        action="append",
        default=[],
    )
    parser.add_argument(
        "--before",
        action="append",
        default=[],
    )
    parser.add_argument(
        "--deep",
        default=0,
        type=int,
    )
    parser.add_argument(
        "-h",
        "--help",
        action="help",
        help="Print this message and return.",
    )
    parser.add_argument(
        "targets",
        metavar="TARGET",
        nargs="*",
    )
    return parser.parse_args(args)


def run(
    *targets: str,
    after: abc.Sequence[str] = (),
    before: abc.Sequence[str] = (),
    deep: int = 0,
) -> None:
    """Write the first matching formatted TOML value or the default."""
    after_data: dict[str, Any]
    before_data: dict[str, Any]
    file: str
    outstream: io.BufferedWriter
    target_data: dict[str, Any]
    before_data = dict()
    for file in select_files(before):
        update(
            before_data,
            load(file),
            deep=deep,
        )
    after_data = dict()
    for file in select_files(after):
        update(
            after_data,
            load(file),
            deep=deep,
        )
    for file in select_files(targets):
        target_data = deepcopy(before_data)
        update(
            target_data,
            load(file),
            deep=deep,
        )
        update(
            target_data,
            after_data,
            deep=deep,
        )
        with open(file, "wb") as outstream:
            tomli_w.dump(target_data, outstream)


def select_files(patterns: abc.Sequence[str], /) -> list[str]:
    """..."""
    return glob.glob(patterns, flags=glob.GLOBSTAR | glob.NEGATE | glob.NODIR)


def update(
    old: dict[str, Any],
    new: dict[str, Any],
    /,
    *,
    deep: int,
) -> None:
    """Return a union of two TOML dictionaries."""
    x: str
    y: Any
    if not deep:
        old.update(new)
        return
    for x, y in new.items():
        if isinstance(y, dict) and isinstance(old.get(x), dict):
            update(
                old[x],
                y,
                deep=deep - 1,
            )
        else:
            old[x] = y
