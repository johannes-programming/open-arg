__all__: list[str] = ["TestStandardStreamClosure"]

import errno
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import IO, Protocol, Self, TypedDict
from unittest.mock import patch

from open_arg import open_arg

MODES: dict[str, tuple[bool, bool]]
MODES = {
    "r": (True, False),
    "w": (False, True),
    "a": (False, True),
    "x": (False, True),
    "r+": (True, True),
    "w+": (True, True),
    "a+": (True, True),
    "x+": (True, True),
}


class _ExceptionContext(Protocol):
    @property
    def exception(self: Self, /) -> OSError:
        """The exception captured by the context manager."""


class _CloseKwargs(TypedDict, total=False):
    closefd: bool


class BodyError(Exception):
    pass


class TestStandardStreamClosure(unittest.TestCase):
    def assert_stream_state(
        self: Self,
        /,
        stream: IO[str],
        fd: int,
        should_close: bool,
    ) -> None:
        with self.subTest(check="file descriptor"):
            self._assert_descriptor_state(fd, should_close)

        with self.subTest(check="stream.closed"):
            self.assertEqual(stream.closed, should_close)

    def _assert_descriptor_state(
        self: Self, /, fd: int, should_close: bool
    ) -> None:
        cm: _ExceptionContext
        if should_close:
            with self.assertRaises(OSError) as cm:
                os.fstat(fd)
            self.assertEqual(cm.exception.errno, errno.EBADF)
        else:
            os.fstat(fd)  # Must not raise.

    def check_case(
        self: Self,
        /,
        mode: str,
        kwargs: _CloseKwargs,
        expected: tuple[bool, bool],
        exceptional: bool,
    ) -> None:
        directory: str
        output_mode: str
        path: Path
        stdin: IO[str]
        stdin_fd: int
        stdout: IO[str]
        stdout_fd: int
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "backing_file"
            path.touch()

            output_mode = "a" if mode.startswith("a") else "w"

            with (
                path.open("r", encoding="utf-8") as stdin,
                path.open(output_mode, encoding="utf-8") as stdout,
            ):
                stdin_fd = stdin.fileno()
                stdout_fd = stdout.fileno()

                self._run_patched_case(
                    stdin, stdout, mode, kwargs, exceptional
                )

                self._check_stream_states(
                    stdin, stdout, stdin_fd, stdout_fd, expected
                )

    def _run_patched_case(
        self: Self,
        /,
        stdin: IO[str],
        stdout: IO[str],
        mode: str,
        kwargs: _CloseKwargs,
        exceptional: bool,
    ) -> None:
        with (
            patch.object(sys, "stdin", stdin),
            patch.object(sys, "stdout", stdout),
        ):
            self._exit_case(mode, kwargs, exceptional)

    def _exit_case(
        self: Self, /, mode: str, kwargs: _CloseKwargs, exceptional: bool
    ) -> None:
        if exceptional:
            with (
                self.assertRaises(BodyError),
                open_arg("-", mode, **kwargs),
            ):
                raise BodyError
        else:
            with open_arg("-", mode, **kwargs):
                pass

    def _check_stream_states(
        self: Self,
        /,
        stdin: IO[str],
        stdout: IO[str],
        stdin_fd: int,
        stdout_fd: int,
        expected: tuple[bool, bool],
    ) -> None:
        # Check before the fixture itself closes either stream.
        with self.subTest(standard_stream="stdin"):
            self.assert_stream_state(stdin, stdin_fd, expected[0])
        with self.subTest(standard_stream="stdout"):
            self.assert_stream_state(stdout, stdout_fd, expected[1])

    def check_all_modes(self: Self, /, exceptional: bool) -> None:
        base_mode: str
        expected: tuple[bool, bool]
        for base_mode, expected in MODES.items():
            self._check_mode_variants(base_mode, expected, exceptional)

    def _check_mode_variants(
        self: Self,
        /,
        base_mode: str,
        expected: tuple[bool, bool],
        exceptional: bool,
    ) -> None:
        suffix: str
        for suffix in ("", "t", "b"):
            self._check_mode_suffix(base_mode, suffix, expected, exceptional)

    def _check_mode_suffix(
        self: Self,
        /,
        base_mode: str,
        suffix: str,
        expected: tuple[bool, bool],
        exceptional: bool,
    ) -> None:
        cases: tuple[_CloseKwargs, ...]
        kwargs: _CloseKwargs
        mode: str
        mode = base_mode + suffix
        cases = ({}, {"closefd": True})
        for kwargs in cases:
            with self.subTest(
                mode=mode,
                closefd=kwargs.get("closefd", "default"),
            ):
                self.check_case(mode, kwargs, expected, exceptional)

    def test_normal_exit(self: Self, /) -> None:
        self.check_all_modes(exceptional=False)

    def test_exceptional_exit(self: Self, /) -> None:
        self.check_all_modes(exceptional=True)


if __name__ == "__main__":
    unittest.main()
