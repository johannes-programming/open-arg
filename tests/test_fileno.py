__all__: list[str] = ["TestFileno"]

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import IO, Final, Self
from unittest.mock import patch

from open_arg import open_arg

MODES: Final[tuple[str, ...]] = tuple(
    base + update + kind
    for base in "rwax"
    for update in ("", "+")
    for kind in ("", "t", "b")
)


class TestFileno(unittest.TestCase):
    def test_simulated_fileno(self: Self, /) -> None:
        mode: str
        for mode in MODES:
            self._simulated_fileno(mode)

    def _simulated_fileno(self: Self, /, mode: str) -> None:
        directory: str
        path: Path
        stdin: IO[str]
        stdout: IO[str]
        with (
            self.subTest(mode=mode),
            tempfile.TemporaryDirectory() as directory,
        ):
            path = Path(directory) / "file"
            path.touch()

            with (
                path.open("r") as stdin,
                path.open("w") as stdout,
                patch.multiple(sys, stdin=stdin, stdout=stdout),
            ):
                self.assertNotEqual(stdin.fileno(), stdout.fileno())
                self._check_simulated_fileno(mode, stdin, stdout)

    def _check_simulated_fileno(
        self: Self, /, mode: str, stdin: IO[str], stdout: IO[str]
    ) -> None:
        borrowed: tuple[object, ...]
        buffering: int
        bufferings: tuple[int, ...]
        stream: IO[str] | IO[bytes]
        borrowed = (
            stdin,
            stdout,
            getattr(stdin, "buffer", None),
            getattr(stdout, "buffer", None),
        )
        bufferings = (-1, 0) if "b" in mode else (-1,)
        for buffering in bufferings:
            with (
                self.subTest(buffering=buffering),
                open_arg("-", mode, buffering=buffering) as stream,
            ):
                self._check_layers(stream, borrowed)
            self.assertTrue(stream.closed)
            self.assertRaises(ValueError, stream.fileno)

    def _check_layers(
        self: Self, /, stream: object, borrowed: tuple[object, ...]
    ) -> None:
        attr: str
        nested: object
        if any(stream is item for item in borrowed):
            return
        if not isinstance(stream, io.IOBase):
            return
        self.assertRaises(io.UnsupportedOperation, stream.fileno)
        for attr in (
            "buffer",
            "raw",
            "_reader_raw",
            "_writer_raw",
            "_reader",
            "_writer",
            "_owned",
        ):
            try:
                nested = getattr(stream, attr)
            except (AttributeError, io.UnsupportedOperation):
                continue
            self._check_layers(nested, borrowed)

    def test_shared_endpoint_fileno(self: Self, /) -> None:
        source: IO[str]
        with tempfile.TemporaryFile(mode="w+") as source:
            with patch.multiple(sys, stdin=source, stdout=source):
                self._check_simulated_fileno("r+", source, source)
                self._check_simulated_fileno("r+b", source, source)

    def test_mixed_endpoint_fileno(self: Self, /) -> None:
        source: IO[str]
        sink: io.StringIO
        with (
            tempfile.TemporaryFile(mode="w+") as source,
            io.StringIO() as sink,
        ):
            with patch.multiple(sys, stdin=source, stdout=sink):
                self._check_simulated_fileno("r+", source, sink)
            with patch.multiple(sys, stdin=sink, stdout=source):
                self._check_simulated_fileno("r+", sink, source)

    def test_conventional_fileno(self: Self, /) -> None:
        mode: str
        for mode in MODES:
            self._conventional_fileno(mode)

    def _conventional_fileno(self: Self, /, mode: str) -> None:
        directory: str
        fd: int
        path: Path
        stream: IO[str] | IO[bytes]
        with (
            self.subTest(mode=mode),
            tempfile.TemporaryDirectory() as directory,
        ):
            path = Path(directory) / "file"

            if "r" in mode:
                path.touch()

            with open_arg(path, mode) as stream:
                fd = stream.fileno()
                self.assertIsInstance(fd, int)
                os.fstat(fd)


if __name__ == "__main__":
    unittest.main()
