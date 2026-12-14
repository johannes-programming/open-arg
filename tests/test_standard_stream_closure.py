__all__: list[str] = ["TestStandardStreamClosure"]

import contextlib
import gc
import io
import os
import sys
import tempfile
import unittest
import weakref
from pathlib import Path
from typing import IO, Final, Self, TypedDict
from unittest.mock import patch

from open_arg import open_arg

MODES: Final[tuple[str, ...]] = ("r", "w", "a", "x", "r+", "w+", "a+", "x+")


class _CloseKwargs(TypedDict, total=False):
    closefd: bool
    buffering: int


class BodyError(Exception):
    pass


class _TextWithBuffer(io.StringIO):
    """A substitute that does not own its byte layer."""

    def __init__(self: Self, /, buffer: io.BytesIO) -> None:
        super().__init__()
        self.buffer = buffer


class TestStandardStreamClosure(unittest.TestCase):
    def assert_stream_state(self: Self, /, stream: IO[str], fd: int) -> None:
        with self.subTest(check="file descriptor"):
            os.fstat(fd)
        with self.subTest(check="stream.closed"):
            self.assertFalse(stream.closed)

    def check_case(
        self: Self,
        /,
        mode: str,
        kwargs: _CloseKwargs,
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

                self._check_stream_states(stdin, stdout, stdin_fd, stdout_fd)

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
        stream: IO[str] | IO[bytes]
        if exceptional:
            with (
                self.assertRaises(BodyError),
                open_arg("-", mode, **kwargs) as stream,
            ):
                raise BodyError
        else:
            with open_arg("-", mode, **kwargs) as stream:
                pass
        self.assertTrue(stream.closed)

    def _check_stream_states(
        self: Self,
        /,
        stdin: IO[str],
        stdout: IO[str],
        stdin_fd: int,
        stdout_fd: int,
    ) -> None:
        # Check before the fixture itself closes either stream.
        with self.subTest(standard_stream="stdin"):
            self.assert_stream_state(stdin, stdin_fd)
        with self.subTest(standard_stream="stdout"):
            self.assert_stream_state(stdout, stdout_fd)

    def check_all_modes(self: Self, /, exceptional: bool) -> None:
        base_mode: str
        for base_mode in MODES:
            self._check_mode_variants(base_mode, exceptional)

    def _check_mode_variants(
        self: Self,
        /,
        base_mode: str,
        exceptional: bool,
    ) -> None:
        suffix: str
        for suffix in ("", "t", "b"):
            self._check_mode_suffix(base_mode, suffix, exceptional)

    def _check_mode_suffix(
        self: Self,
        /,
        base_mode: str,
        suffix: str,
        exceptional: bool,
    ) -> None:
        cases: tuple[_CloseKwargs, ...]
        kwargs: _CloseKwargs
        mode: str
        mode = base_mode + suffix
        cases = ({}, {"closefd": True})
        if suffix == "b":
            cases += ({"buffering": 0}, {"buffering": 0, "closefd": True})
        for kwargs in cases:
            with self.subTest(
                mode=mode,
                closefd=kwargs.get("closefd", "default"),
                buffering=kwargs.get("buffering", "default"),
            ):
                self.check_case(mode, kwargs, exceptional)

    def test_normal_exit(self: Self, /) -> None:
        self.check_all_modes(exceptional=False)

    def test_exceptional_exit(self: Self, /) -> None:
        self.check_all_modes(exceptional=True)

    def test_text_only_streams(self: Self, /) -> None:
        sink: io.StringIO
        source: io.StringIO
        stream: IO[str]
        with (
            io.StringIO("input") as source,
            io.StringIO() as sink,
            patch.multiple(sys, stdin=source, stdout=sink),
            open_arg("-", "r+") as stream,
        ):
            self.assertEqual(stream.read(), "input")
            stream.write("output")
            self.assertRaises(io.UnsupportedOperation, stream.fileno)
            stream.close()
            self.assertTrue(stream.closed)
            self.assertFalse(source.closed)
            self.assertFalse(sink.closed)
            self.assertEqual(sink.getvalue(), "output")

    def test_mixed_text_and_byte_streams(self: Self, /) -> None:
        buffer: io.BytesIO
        sink: io.TextIOWrapper
        source: io.StringIO
        stream: IO[str]
        with (
            io.StringIO("input") as source,
            io.BytesIO() as buffer,
            io.TextIOWrapper(buffer, encoding="utf-8") as sink,
            patch.multiple(sys, stdin=source, stdout=sink),
            open_arg("-", "r+", encoding="utf-8") as stream,
        ):
            self.assertEqual(stream.read(), "input")
            stream.write("output")
            self.assertRaises(io.UnsupportedOperation, stream.fileno)
            stream.close()
            self.assertTrue(stream.closed)
            self.assertFalse(source.closed)
            self.assertFalse(sink.closed)
            self.assertEqual(buffer.getvalue(), b"output")

    def test_unused_wrappers_are_not_retained(self: Self, /) -> None:
        mode: str
        for mode in ("r", "w", "r+", "rb", "wb", "r+b"):
            self._check_wrapper_reference_mode(mode)

    def _check_wrapper_reference_mode(self: Self, /, mode: str) -> None:
        buffering: int
        bufferings: tuple[int, ...]
        bufferings = (-1, 0) if "b" in mode else (-1,)
        for buffering in bufferings:
            with self.subTest(mode=mode, buffering=buffering):
                self._check_wrapper_references(mode, buffering)

    def _check_wrapper_references(
        self: Self, /, mode: str, buffering: int
    ) -> None:
        sink: io.BytesIO
        source: io.BytesIO
        stack: contextlib.ExitStack
        stdin: _TextWithBuffer
        stdin_ref: weakref.ReferenceType[_TextWithBuffer]
        stdout: _TextWithBuffer
        stdout_ref: weakref.ReferenceType[_TextWithBuffer]
        stream: IO[str] | IO[bytes]
        with (
            io.BytesIO(b"input") as source,
            io.BytesIO() as sink,
            contextlib.ExitStack() as stack,
        ):
            stdin = _TextWithBuffer(source)
            stdout = _TextWithBuffer(sink)
            stdin_ref = weakref.ref(stdin)
            stdout_ref = weakref.ref(stdout)
            with patch.multiple(sys, stdin=stdin, stdout=stdout):
                stream = stack.enter_context(
                    open_arg("-", mode, buffering=buffering)
                )
            del stdin, stdout
            gc.collect()
            self.assertIsNone(stdin_ref())
            self.assertIsNone(stdout_ref())
            self.assertFalse(stream.closed)
            self.assertRaises(io.UnsupportedOperation, stream.fileno)
        self.assertTrue(stream.closed)

    def test_dash_requires_closefd(self: Self, /) -> None:
        mode: str
        for mode in ("r", "w", "r+", "rb", "wb", "r+b"):
            self._check_dash_closefd_mode(mode)

    def _check_dash_closefd_mode(self: Self, /, mode: str) -> None:
        buffering: int
        bufferings: tuple[int, ...]
        bufferings = (-1, 0) if "b" in mode else (-1,)
        for buffering in bufferings:
            with (
                self.subTest(mode=mode, buffering=buffering),
                self.assertRaises(ValueError),
                open_arg("-", mode, buffering=buffering, closefd=False),
            ):
                pass


if __name__ == "__main__":
    unittest.main()
