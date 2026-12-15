from __future__ import annotations

__all__: list[str] = ["OpenArgTests"]

import io
import os
import sys
import tempfile
import unittest
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import IO, TYPE_CHECKING, Protocol, Self, TypedDict
from unittest.mock import patch

from open_arg import open_arg

if TYPE_CHECKING:
    from collections import abc
    from contextlib import AbstractContextManager


class _ExceptionContext(Protocol):
    @property
    def exception(self: Self, /) -> Exception:
        """The exception captured by the context manager."""


class _OpenKwargs(TypedDict, total=False):
    buffering: int
    closefd: bool
    encoding: str
    errors: str
    mode: str
    newline: str


class Index:
    def __init__(self: Self, /, value: int) -> None:
        self.value = value

    def __index__(self: Self, /) -> int:
        return self.value


class BytePath:
    def __init__(self: Self, /, value: bytes) -> None:
        self.value = value

    def __fspath__(self: Self, /) -> bytes:
        return self.value


class BrokenIndexPath:
    def __index__(self: Self, /) -> int:
        raise TypeError("broken __index__")

    def __fspath__(self: Self, /) -> str:
        return "-"


class OpenArgTests(unittest.TestCase):
    def setUp(self: Self, /) -> None:
        directory: tempfile.TemporaryDirectory[str]
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "sample.txt"
        self.path.write_bytes(b"abc\ndef\n")

    @contextmanager
    def standard_streams(self: Self) -> abc.Iterator[tuple[IO[str], IO[str]]]:
        """Two direction-specific handles to one file, without truncating it."""
        fd: int
        sink: IO[str]
        source: IO[str]
        with open(self.path, encoding="utf-8") as source:
            fd = os.open(self.path, os.O_WRONLY)
            with (
                os.fdopen(fd, "w", encoding="utf-8") as sink,
                patch.multiple(sys, stdin=source, stdout=sink),
            ):
                yield source, sink

    def test_ordinary_path_types(self: Self, /) -> None:
        path: str | bytes | Path | BytePath
        for path in (
            str(self.path),
            os.fsencode(self.path),
            self.path,
            BytePath(os.fsencode(self.path)),
        ):
            with self.subTest(path=path):
                self._check_ordinary_path_type(path)

    def _check_ordinary_path_type(
        self: Self, /, path: str | bytes | Path | BytePath
    ) -> None:
        stream: IO[str]
        with open_arg(path, encoding="utf-8") as stream:
            self.assertEqual(stream.read(), "abc\ndef\n")
        self.assertTrue(stream.closed)

    def test_ordinary_text_parameters(self: Self, /) -> None:
        stream: IO[str]
        with open_arg(
            self.path, "w", encoding="utf-8", newline="\r\n"
        ) as stream:
            self.assertEqual(stream.write("é\n"), 2)
        self.assertEqual(self.path.read_bytes(), "é\r\n".encode())
        with open_arg(self.path, encoding="utf-8", newline="") as stream:
            self.assertEqual(stream.read(), "é\r\n")

    def test_ordinary_encoding_errors(self: Self, /) -> None:
        stream: IO[str]
        self.path.write_bytes(b"a\xffb")
        with open_arg(self.path, encoding="ascii", errors="replace") as stream:
            self.assertEqual(stream.read(), "a\ufffdb")

    def test_ordinary_binary_and_buffering(self: Self, /) -> None:
        stream: IO[bytes]
        with open_arg(self.path, "wb", buffering=0) as stream:
            self.assertEqual(stream.write(b"\x00\xff"), 2)
        with open_arg(self.path, "rb", buffering=Index(0)) as stream:
            self.assertEqual(stream.read(), b"\x00\xff")

    def test_ordinary_append_and_exclusive_creation(self: Self, /) -> None:
        stream: IO[bytes]
        with open_arg(self.path, "ab") as stream:
            stream.write(b"ghi")
        self.assertEqual(self.path.read_bytes(), b"abc\ndef\nghi")
        with self.assertRaises(FileExistsError):
            with open_arg(self.path, "xb"):
                pass
        self.path.unlink()
        with open_arg(self.path, "xb") as stream:
            stream.write(b"new")
        self.assertEqual(self.path.read_bytes(), b"new")

    def test_ordinary_update(self: Self, /) -> None:
        stream: IO[bytes]
        with open_arg(self.path, "r+b") as stream:
            self.assertEqual(stream.read(3), b"abc")
            stream.seek(0)
            stream.write(b"ABC")
        self.assertEqual(self.path.read_bytes(), b"ABC\ndef\n")

    def test_missing_ordinary_file(self: Self, /) -> None:
        with self.assertRaises(FileNotFoundError):
            with open_arg(self.path.with_name("missing")):
                pass

    def test_descriptor_closefd_false(self: Self, /) -> None:
        wrap: type[int] | type[Index]
        for wrap in (int, Index):
            with self.subTest(wrap=wrap):
                self._check_descriptor_closefd_false(wrap)

    def _check_descriptor_closefd_false(
        self: Self, /, wrap: type[int] | type[Index]
    ) -> None:
        fd: int
        stream: IO[bytes]
        fd = os.open(self.path, os.O_RDONLY)
        try:
            with open_arg(wrap(fd), "rb", closefd=False) as stream:
                self.assertEqual(stream.read(), b"abc\ndef\n")
            self.assertTrue(stream.closed)
            os.fstat(fd)
        finally:
            with suppress(OSError):
                os.close(fd)

    def test_descriptor_closefd_true(self: Self, /) -> None:
        fd: int
        stream: IO[bytes]
        fd = os.open(self.path, os.O_RDONLY)
        try:
            with open_arg(fd, "rb", closefd=True) as stream:
                self.assertEqual(stream.read(3), b"abc")
            with self.assertRaises(OSError):
                os.fstat(fd)
        finally:
            with suppress(OSError):
                os.close(fd)

    def test_custom_opener(self: Self, /) -> None:
        calls: list[tuple[str, int]]
        stream: IO[bytes]
        calls = []

        def opener(path: str, flags: int) -> int:
            calls.append((path, flags))
            return os.open(path, flags)

        with open_arg(self.path, "rb", opener=opener) as stream:
            self.assertEqual(stream.read(), b"abc\ndef\n")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], str(self.path))
        self.assertEqual(calls[0][1] & os.O_ACCMODE, os.O_RDONLY)

    def test_ordinary_context_propagates_exception_and_closes(
        self: Self, /
    ) -> None:
        stream: IO[str]

        class Sentinel(Exception):
            pass

        with self.assertRaises(Sentinel):
            with open_arg(self.path) as stream:
                raise Sentinel
        self.assertTrue(stream.closed)

    def test_dash_path_types_text_read(self: Self, /) -> None:
        path: str | bytes | Path | BytePath
        source: IO[str]
        stream: IO[str]
        for path in ("-", b"-", Path("-"), BytePath(b"-")):
            with (
                self.subTest(path=path),
                open(self.path, encoding="utf-8") as source,
                patch.object(sys, "stdin", source),
                open_arg(path, "r", encoding="utf-8") as stream,
            ):
                self.assertTrue(stream.readable())
                self.assertFalse(stream.writable())
                self.assertEqual(stream.read(), "abc\ndef\n")

    def test_dash_text_write(self: Self, /) -> None:
        sink: IO[str]
        stream: IO[str]
        with (
            open(self.path, "w", encoding="utf-8", newline="\n") as sink,
            patch.object(sys, "stdout", sink),
        ):
            with open_arg("-", "w", encoding="utf-8", newline="\n") as stream:
                self.assertTrue(stream.writable())
                self.assertFalse(stream.readable())
                self.assertEqual(stream.write("é\n"), 2)
                stream.flush()
        self.assertEqual(self.path.read_bytes(), "é\n".encode())

    def test_dash_binary_read(self: Self, /) -> None:
        data: bytes
        source: IO[str]
        stream: IO[bytes]
        data = b"\x00\xff\r\n"
        self.path.write_bytes(data)
        with (
            open(self.path, encoding="utf-8") as source,
            patch.object(sys, "stdin", source),
        ):
            with open_arg("-", "rb") as stream:
                self.assertEqual(stream.read(), data)

    def test_dash_binary_write(self: Self, /) -> None:
        data: bytes
        sink: IO[str]
        stream: IO[bytes]
        data = b"\x00\xff\r\n"
        with (
            open(self.path, "w", encoding="utf-8") as sink,
            patch.object(sys, "stdout", sink),
        ):
            with open_arg("-", "wb") as stream:
                self.assertEqual(stream.write(data), len(data))
                stream.flush()
        self.assertEqual(self.path.read_bytes(), data)

    def test_dash_text_newline_and_encoding(self: Self, /) -> None:
        data: bytes
        source: IO[str]
        stream: IO[str]
        data = "é\r\n".encode()
        self.path.write_bytes(data)
        with (
            open(self.path, encoding="utf-8", newline="") as source,
            patch.object(sys, "stdin", source),
        ):
            with open_arg("-", "r", encoding="utf-8", newline="") as stream:
                self.assertEqual(stream.read(), "é\r\n")

    def test_dash_decoding_error_is_not_concealed(self: Self, /) -> None:
        source: IO[str]
        stream: IO[str]
        self.path.write_bytes(b"a\xffb")
        with (
            open(self.path, encoding="ascii", errors="strict") as source,
            patch.object(sys, "stdin", source),
            self.assertRaises(UnicodeDecodeError),
        ):
            with open_arg(
                "-", "r", encoding="ascii", errors="strict"
            ) as stream:
                stream.read()

    def test_dash_unsupported_direction(self: Self, /) -> None:
        sink: IO[str]
        source: IO[str]
        stream: IO[str]
        with (
            open(self.path, encoding="utf-8") as source,
            patch.object(sys, "stdin", source),
            open_arg("-", "r", encoding="utf-8") as stream,
        ):
            with self.assertRaises(io.UnsupportedOperation):
                stream.write("not writable")
        with (
            open(self.path, "w", encoding="utf-8") as sink,
            patch.object(sys, "stdout", sink),
            open_arg("-", "w", encoding="utf-8") as stream,
        ):
            with self.assertRaises(io.UnsupportedOperation):
                stream.read()

    def test_dash_input_captured_at_entry(self: Self, /) -> None:
        captured: io.StringIO
        manager: AbstractContextManager[IO[str]]
        other: io.StringIO
        stream: IO[str]
        # Construct the context before replacing stdin; replace it again inside.
        manager = open_arg("-", "r")
        with (
            io.StringIO("captured") as captured,
            io.StringIO("other") as other,
            patch.object(sys, "stdin", captured),
            manager as stream,
        ):
            with patch.object(sys, "stdin", other):
                self.assertEqual(stream.read(), "captured")

    def test_dash_output_captured_at_entry(self: Self, /) -> None:
        captured: IO[str]
        manager: AbstractContextManager[IO[str]]
        other: IO[str]
        other_path: Path
        stream: IO[str]
        manager = open_arg("-", "w", encoding="utf-8")
        other_path = self.path.with_name("other.txt")
        with (
            open(self.path, "w", encoding="utf-8") as captured,
            open(other_path, "w", encoding="utf-8") as other,
            patch.object(sys, "stdout", captured),
            manager as stream,
        ):
            with patch.object(sys, "stdout", other):
                stream.write("captured")
                stream.flush()
        self.assertEqual(self.path.read_bytes(), b"captured")
        self.assertEqual(other_path.read_bytes(), b"")

    def test_dash_duplex_fileno_is_ambiguous(self: Self, /) -> None:
        sink: IO[str]
        source: IO[str]
        stream: IO[str]
        with self.standard_streams() as (source, sink):
            self.assertNotEqual(source.fileno(), sink.fileno())
            with open_arg("-", "r+", encoding="utf-8") as stream:
                self.assertTrue(stream.readable())
                self.assertTrue(stream.writable())
                self.assertRaises(io.UnsupportedOperation, stream.fileno)

    def test_dash_duplex_captures_both_directions(self: Self, /) -> None:
        fd: int
        io_rb: io.FileIO
        io_wb: io.FileIO
        sink: IO[str]
        source: IO[str]
        stream: IO[bytes]
        # Share an OS file offset using dup; avoid read-ahead and write buffering.
        fd = os.open(self.path, os.O_RDWR)
        try:
            io_rb = os.fdopen(os.dup(fd), "rb", buffering=0)
            io_wb = os.fdopen(os.dup(fd), "wb", buffering=0)
            with (
                io.TextIOWrapper(io_rb, encoding="utf-8") as source,
                io.TextIOWrapper(io_wb, encoding="utf-8") as sink,
                patch.multiple(sys, stdin=source, stdout=sink),
                open_arg("-", "r+b", buffering=0) as stream,
            ):
                self._check_duplex_capture(stream)
            self.assertEqual(self.path.read_bytes(), b"abcXYZf\n")
        finally:
            os.close(fd)

    def _check_duplex_capture(self: Self, /, stream: IO[bytes]) -> None:
        other_in: io.StringIO
        other_out: io.StringIO
        with (
            io.StringIO("wrong") as other_in,
            io.StringIO() as other_out,
        ):
            with patch.multiple(sys, stdin=other_in, stdout=other_out):
                self.assertEqual(stream.read(3), b"abc")
                self.assertEqual(stream.write(b"XYZ"), 3)
                stream.flush()
            self.assertEqual(other_out.getvalue(), "")

    def test_dash_context_does_not_suppress_exception(self: Self, /) -> None:
        source: IO[str]

        class Sentinel(Exception):
            pass

        with (
            open(self.path, encoding="utf-8") as source,
            patch.object(sys, "stdin", source),
            self.assertRaises(Sentinel),
        ):
            with open_arg("-", "r", encoding="utf-8"):
                raise Sentinel

    def test_broken_index_is_not_treated_as_a_path(self: Self, /) -> None:
        source: IO[str]
        with (
            open(self.path, encoding="utf-8") as source,
            patch.object(sys, "stdin", source),
            self.assertRaises(TypeError),
        ):
            with open_arg(BrokenIndexPath()):
                pass

    def test_invalid_arguments_match_builtin_open(self: Self, /) -> None:
        cases: tuple[_OpenKwargs, ...]
        kwargs: _OpenKwargs
        # All values obey the documented types but are invalid combinations.
        cases = (
            {"mode": ""},
            {"mode": "rr"},
            {"mode": "rr", "buffering": 2**100},
            {"mode": "rr", "encoding": "utf-8\0"},
            {"mode": "rw"},
            {"mode": "rbt"},
            {"mode": "r?"},
            {"mode": "rb", "encoding": "utf-8"},
            {"mode": "rb", "errors": "strict"},
            {"mode": "rb", "newline": "\n"},
            {"mode": "r", "buffering": 0},
            {"mode": "r", "newline": "invalid"},
            {"mode": "r", "encoding": "no-such-codec-open-arg-test"},
            {"mode": "r", "closefd": False},
        )
        for kwargs in cases:
            with self.subTest(kwargs=kwargs):
                self._check_invalid_arguments(kwargs)

    def _check_invalid_arguments(self: Self, /, kwargs: _OpenKwargs) -> None:
        dash_error: _ExceptionContext
        expected_type: type[Exception]
        ordinary_error: _ExceptionContext
        try:
            with open(self.path, **kwargs):
                pass
        except Exception as exc:
            expected_type = type(exc)
        else:
            self.fail(f"Invalid test case accepted by open: {kwargs!r}")
        with self.assertRaises(expected_type) as ordinary_error:
            with open_arg(self.path, **kwargs):
                pass
        self.assertIs(type(ordinary_error.exception), expected_type)
        with self.standard_streams():
            with (
                self.assertRaises(expected_type) as dash_error,
                open_arg("-", **kwargs),
            ):
                pass
            self.assertIs(type(dash_error.exception), expected_type)


if __name__ == "__main__":
    unittest.main()
