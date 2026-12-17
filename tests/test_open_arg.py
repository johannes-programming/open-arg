"""Test the open_arg context manager."""

from __future__ import annotations

__all__: list[str] = [
    "TestOpenArgArguments",
    "TestOpenArgFiles",
    "TestOpenArgStandardStreams",
]

import io
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from typing import Any, BinaryIO, Self, TextIO
from unittest.mock import patch

from open_arg import open_arg


class TestOpenArgArguments(unittest.TestCase):
    """Test argument validation."""

    def test_missing_file_argument(self: Self, /) -> None:
        """Verify that a missing file argument raises TypeError."""
        with self.assertRaises(TypeError):
            with open_arg():
                self.fail("The file argument is required")

    def test_duplicate_file_argument(self: Self, /) -> None:
        """Verify that duplicate file arguments raise TypeError."""
        with self.assertRaises(TypeError):
            with open_arg("-", file="-"):
                self.fail("Duplicate file arguments must be rejected")

    def test_unknown_keyword_argument(self: Self, /) -> None:
        """Verify that unknown keyword arguments raise TypeError."""
        with self.assertRaises(TypeError):
            with open_arg("-", unknown=True):
                self.fail("Unknown keyword arguments must be rejected")


class TestOpenArgFiles(unittest.TestCase):
    """Test file operations."""

    def setUp(self: Self, /) -> None:
        """Create a temporary directory and register its cleanup."""
        directory: tempfile.TemporaryDirectory[str]
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "example.txt"

    def test_default_read_mode(self: Self, /) -> None:
        """Verify default text reading and automatic stream closure."""
        stream: TextIO
        self.path.write_bytes(b"hello\n")
        with open_arg(self.path) as stream:
            self.assertEqual(stream.read(), "hello\n")
            self.assertFalse(stream.closed)
        self.assertTrue(stream.closed)

    def test_keyword_arguments_and_encoding(self: Self, /) -> None:
        """Verify keyword arguments and UTF-16 encoding."""
        stream: TextIO
        with open_arg(file=self.path, mode="w", encoding="utf-16") as stream:
            stream.write("Grüezi")
        self.assertTrue(stream.closed)
        with open_arg(file=self.path, encoding="utf-16") as stream:
            self.assertEqual(stream.read(), "Grüezi")

    def test_binary_read_and_write(self: Self, /) -> None:
        """Verify binary reading and writing."""
        payload: bytes
        stream: BinaryIO
        payload = b"\x00\xff\x80\n"
        with open_arg(str(self.path), "wb") as stream:
            self.assertEqual(stream.write(payload), len(payload))
        self.assertEqual(self.path.read_bytes(), payload)
        with open_arg(str(self.path), "rb") as stream:
            self.assertEqual(stream.read(), payload)
        self.assertTrue(stream.closed)

    def test_append_preserves_existing_content(self: Self, /) -> None:
        """Verify that append mode preserves existing content."""
        stream: TextIO
        self.path.write_bytes(b"first\n")
        with open_arg(
            self.path, "a", encoding="utf-8", newline="\n"
        ) as stream:
            stream.write("second\n")
        self.assertEqual(self.path.read_bytes(), b"first\nsecond\n")

    def test_write_truncates_existing_file(self: Self, /) -> None:
        """Verify that write mode truncates an existing file."""
        stream: TextIO
        self.path.write_bytes(b"old contents")
        with open_arg(self.path, "w", encoding="utf-8") as stream:
            stream.write("new")
        self.assertEqual(self.path.read_bytes(), b"new")

    def test_exclusive_creation(self: Self, /) -> None:
        """Verify that exclusive creation rejects existing files."""
        stream: BinaryIO
        with open_arg(self.path, "xb") as stream:
            stream.write(b"first")
        with self.assertRaises(FileExistsError):
            with open_arg(self.path, "xb"):
                self.fail("An existing file must not be opened in x mode")
        self.assertEqual(self.path.read_bytes(), b"first")

    def test_update_mode(self: Self, /) -> None:
        """Verify reading and writing in binary update mode."""
        stream: BinaryIO
        self.path.write_bytes(b"abc")
        with open_arg(self.path, "r+b") as stream:
            self.assertEqual(stream.read(1), b"a")
            stream.seek(1)
            stream.write(b"Z")
            stream.seek(0)
            self.assertEqual(stream.read(), b"aZc")
        self.assertEqual(self.path.read_bytes(), b"aZc")

    def test_newline_argument(self: Self, /) -> None:
        """Verify newline preservation and translation."""
        stream: TextIO
        self.path.write_bytes(b"a\r\nb\rc\n")
        with open_arg(self.path, "r", newline="") as stream:
            self.assertEqual(stream.read(), "a\r\nb\rc\n")
        with open_arg(self.path, "r", newline=None) as stream:
            self.assertEqual(stream.read(), "a\nb\nc\n")

    def test_file_descriptor_and_closefd(self: Self, /) -> None:
        """Verify that closefd=False preserves the file descriptor."""
        descriptor: int
        stream: BinaryIO
        self.path.write_bytes(b"data")
        descriptor = os.open(self.path, os.O_RDONLY)
        self.addCleanup(os.close, descriptor)
        with open_arg(descriptor, "rb", closefd=False) as stream:
            self.assertEqual(stream.read(), b"data")
        self.assertTrue(stream.closed)
        os.lseek(descriptor, 0, os.SEEK_SET)
        self.assertEqual(os.read(descriptor, 4), b"data")

    def test_missing_file(self: Self, /) -> None:
        """Verify that reading a missing file raises FileNotFoundError."""
        with self.assertRaises(FileNotFoundError):
            with open_arg(self.path):
                self.fail("A missing file must not be opened for reading")

    def test_invalid_file_mode(self: Self, /) -> None:
        """Verify that an invalid file mode raises ValueError."""
        with self.assertRaises(ValueError):
            with open_arg(self.path, "invalid"):
                self.fail("An invalid mode must be rejected")

    def test_file_closed_when_body_raises(self: Self, /) -> None:
        """Verify that an exception closes the file stream."""
        error: RuntimeError
        raised: Any
        stream: TextIO
        error = RuntimeError("body failed")
        with self.assertRaises(RuntimeError) as raised:
            with open_arg(self.path, "w") as stream:
                raise error
        self.assertIs(raised.exception, error)
        self.assertTrue(stream.closed)


class TestOpenArgStandardStreams(unittest.TestCase):
    """Test standard stream handling."""

    def setUp(self: Self, /) -> None:
        """Replace standard streams and register their cleanup."""
        stdin_patch: Any
        stdout_patch: Any
        self.stdin = io.TextIOWrapper(io.BytesIO(b"input\n"), encoding="utf-8")
        self.stdout = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        self.addCleanup(self.stdin.close)
        self.addCleanup(self.stdout.close)
        stdin_patch = patch.object(sys, "stdin", self.stdin)
        stdout_patch = patch.object(sys, "stdout", self.stdout)
        stdin_patch.start()
        self.addCleanup(stdin_patch.stop)
        stdout_patch.start()
        self.addCleanup(stdout_patch.stop)

    def test_default_dash_reads_text_stdin(self: Self, /) -> None:
        """Verify that '-' defaults to text standard input."""
        stream: TextIO
        with open_arg("-") as stream:
            self.assertIs(stream, self.stdin)
            self.assertEqual(stream.read(), "input\n")
        self.assertFalse(self.stdin.closed)

    def test_explicit_text_read_modes(self: Self, /) -> None:
        """Verify text standard input modes."""
        mode: str
        stack: ExitStack
        stream: TextIO
        for mode in ("r", "rt", "r+"):
            with self.subTest(mode=mode), ExitStack() as stack:
                self.stdin.seek(0)
                stream = stack.enter_context(open_arg(file="-", mode=mode))
                self.assertIs(stream, self.stdin)
                self.assertEqual(stream.read(), "input\n")
                stack.close()
                self.assertFalse(self.stdin.closed)

    def test_binary_read_modes(self: Self, /) -> None:
        """Verify binary standard input modes."""
        mode: str
        stack: ExitStack
        stream: BinaryIO
        for mode in ("rb", "br", "r+b"):
            with self.subTest(mode=mode), ExitStack() as stack:
                self.stdin.buffer.seek(0)
                stream = stack.enter_context(open_arg("-", mode))
                self.assertIs(stream, self.stdin.buffer)
                self.assertEqual(stream.read(), b"input\n")
                stack.close()
                self.assertFalse(self.stdin.buffer.closed)

    def test_text_output_modes(self: Self, /) -> None:
        """Verify text standard output modes."""
        mode: str
        stack: ExitStack
        stream: TextIO
        for mode in ("w", "a", "x", "wt", "at", "xt", "w+"):
            with self.subTest(mode=mode), ExitStack() as stack:
                self.stdout.seek(0)
                self.stdout.truncate(0)
                stream = stack.enter_context(open_arg("-", mode))
                self.assertIs(stream, self.stdout)
                stream.write("Grüezi\n")
                stack.close()
                self.assertFalse(self.stdout.closed)
                self.stdout.flush()
                self.stdout.seek(0)
                self.assertEqual(self.stdout.read(), "Grüezi\n")

    def test_binary_output_modes(self: Self, /) -> None:
        """Verify binary standard output modes."""
        mode: str
        stack: ExitStack
        stream: BinaryIO
        for mode in ("wb", "ab", "xb", "bw", "w+b"):
            with self.subTest(mode=mode), ExitStack() as stack:
                self.stdout.buffer.seek(0)
                self.stdout.buffer.truncate(0)
                stream = stack.enter_context(open_arg("-", mode))
                self.assertIs(stream, self.stdout.buffer)
                stream.write(b"\x00\xff")
                stack.close()
                self.assertFalse(self.stdout.buffer.closed)
                self.assertEqual(self.stdout.buffer.getvalue(), b"\x00\xff")

    def test_unsupported_dash_modes(self: Self, /) -> None:
        """Verify that unsupported modes for '-' raise ValueError."""
        mode: str
        for mode in ("", "b", "t", "+", "q"):
            with (
                self.subTest(mode=mode),
                self.assertRaises(ValueError),
                open_arg("-", mode),
            ):
                self.fail("An unsupported mode must be rejected")
        self.assertFalse(self.stdin.closed)
        self.assertFalse(self.stdout.closed)

    def test_standard_streams_remain_open_on_exception(self: Self, /) -> None:
        """Verify that exceptions leave standard streams open."""
        expected: io.TextIOWrapper | BinaryIO
        mode: str
        for mode, expected in (
            ("r", self.stdin),
            ("rb", self.stdin.buffer),
            ("w", self.stdout),
            ("wb", self.stdout.buffer),
        ):
            with self.subTest(mode=mode):
                self._assert_stream_remains_open_on_exception(mode, expected)

    def _assert_stream_remains_open_on_exception(
        self: Self,
        /,
        mode: str,
        expected: io.TextIOWrapper | BinaryIO,
    ) -> None:
        """Assert that the expected stream stays open on exception."""
        error: RuntimeError
        raised: Any
        stream: BinaryIO | TextIO
        error = RuntimeError("body failed")
        with self.assertRaises(RuntimeError) as raised:
            with open_arg("-", mode) as stream:
                self.assertIs(stream, expected)
                raise error
        self.assertIs(raised.exception, error)
        self.assertFalse(expected.closed)


if __name__ == "__main__":
    unittest.main()
