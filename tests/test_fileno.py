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
        stdin_fd: int
        stdout: IO[str]
        stdout_fd: int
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
                stdin_fd = stdin.fileno()
                stdout_fd = stdout.fileno()

                self.assertNotEqual(stdin_fd, stdout_fd)

                self._check_simulated_fileno(mode, stdin_fd, stdout_fd)

    def _check_simulated_fileno(
        self: Self, /, mode: str, stdin_fd: int, stdout_fd: int
    ) -> None:
        stream: IO[str] | IO[bytes]
        with open_arg("-", mode) as stream:
            if "+" in mode:
                self.assertRaises(io.UnsupportedOperation, stream.fileno)
            elif "r" in mode:
                self.assertEqual(stream.fileno(), stdin_fd)
            else:
                self.assertEqual(stream.fileno(), stdout_fd)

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
