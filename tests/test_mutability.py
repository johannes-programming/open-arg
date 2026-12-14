"""Test the public data attributes of streams returned by open_arg."""

from __future__ import annotations

__all__: list[str] = ["TestMutability"]

import io
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, Self
from unittest.mock import patch

from open_arg import open_arg

if TYPE_CHECKING:
    from collections import abc


class TextOnlyWithWriteThrough(io.StringIO):
    """A text-only endpoint that advertises write-through behaviour."""

    @property
    def write_through(self: Self, /) -> bool:
        return True


class TestMutability(unittest.TestCase):
    @contextmanager
    def streams(
        self: Self,
        /,
        mode: str,
        buffering: int = -1,
        shared: bool = False,
    ) -> abc.Iterator[tuple[IO[str] | IO[bytes], IO[str] | IO[bytes]]]:
        """Provide a simulation and a regular file opened the same way."""
        directory: str
        dst: io.TextIOWrapper
        path: Path
        reference: IO[str] | IO[bytes]
        simulated: IO[str] | IO[bytes]
        src: io.TextIOWrapper
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference"
            if "x" not in mode:
                path.write_bytes(b"abc\n")
            with (
                io.TextIOWrapper(io.BytesIO(b"abc\n")) as src,
                io.TextIOWrapper(io.BytesIO()) as dst,
                patch.multiple(sys, stdin=src, stdout=src if shared else dst),
                open(path, mode, buffering=buffering) as reference,
                open_arg("-", mode, buffering=buffering) as simulated,
            ):
                yield simulated, reference

    def check_read_only(
        self: Self,
        /,
        stream: object,
        attribute: str,
    ) -> None:
        """Getting works; setting and deletion fail without side effects."""
        original: object
        original = getattr(stream, attribute)
        self.check_rejects_mutation(stream, attribute)
        self.assertEqual(getattr(stream, attribute), original)

    def check_rejects_mutation(
        self: Self,
        /,
        stream: object,
        attribute: str,
    ) -> None:
        with self.assertRaises(AttributeError):
            delattr(stream, attribute)
        with self.assertRaises(AttributeError):
            setattr(stream, attribute, object())
        with self.assertRaises(AttributeError):
            delattr(stream, attribute)

    def check_mutable(
        self: Self,
        /,
        stream: object,
        attribute: str,
    ) -> None:
        """Deletion works even before the first assignment; no fallback."""
        original: object
        replacement: object
        original = getattr(stream, attribute)
        replacement = object()
        try:
            delattr(stream, attribute)
            with self.assertRaises(AttributeError):
                getattr(stream, attribute)
            setattr(stream, attribute, replacement)
            self.assertIs(getattr(stream, attribute), replacement)
            delattr(stream, attribute)
            with self.assertRaises(AttributeError):
                getattr(stream, attribute)
            setattr(stream, attribute, original)
            setattr(stream, attribute, replacement)
            self.assertIs(getattr(stream, attribute), replacement)
        finally:
            setattr(stream, attribute, original)

    def check_unavailable(
        self: Self,
        /,
        stream: object,
        attribute: str,
        error: type[Exception],
    ) -> None:
        with self.assertRaises(error):
            getattr(stream, attribute)
        self.check_rejects_mutation(stream, attribute)
        with self.assertRaises(error):
            getattr(stream, attribute)

    def check_read_only_subtest(
        self: Self, /, stream: object, attribute: str
    ) -> None:
        with self.subTest(attribute=attribute):
            self.check_read_only(stream, attribute)

    def check_raw(self: Self, /, simulated: object, reference: object) -> None:
        attribute: str
        stream: object
        self.assertEqual(getattr(simulated, "name"), "-")
        self.assertEqual(
            getattr(simulated, "mode"), getattr(reference, "mode")
        )
        self.assertIs(getattr(simulated, "closefd"), True)
        for stream in (simulated, reference):
            self.check_mutable(stream, "name")
            for attribute in ("mode", "closefd", "closed"):
                self.check_read_only_subtest(stream, attribute)

    def check_buffered(
        self: Self,
        /,
        simulated: object,
        reference: object,
        paired: bool = False,
    ) -> None:
        attribute: str
        stream: object
        self.assertEqual(getattr(simulated, "name"), "-")
        self.assertEqual(
            getattr(simulated, "mode"), getattr(reference, "mode")
        )
        for stream in (simulated, reference):
            for attribute in ("name", "mode", "closed"):
                self.check_read_only_subtest(stream, attribute)
        self.check_read_only(reference, "raw")
        if paired:
            self.check_unavailable(simulated, "raw", io.UnsupportedOperation)
        else:
            self.check_read_only(simulated, "raw")
            self.check_raw(
                getattr(simulated, "raw"), getattr(reference, "raw")
            )

    def check_text(
        self: Self,
        /,
        simulated: object,
        reference: object,
        paired: bool = False,
    ) -> None:
        attribute: str
        stream: object
        self.assertEqual(getattr(simulated, "name"), "-")
        self.assertEqual(
            getattr(simulated, "mode"), getattr(reference, "mode")
        )
        for stream in (simulated, reference):
            self.check_mutable(stream, "mode")
            for attribute in (
                "name",
                "closed",
                "encoding",
                "errors",
                "newlines",
                "buffer",
                "line_buffering",
                "write_through",
            ):
                self.check_read_only_subtest(stream, attribute)
        self.check_buffered(
            getattr(simulated, "buffer"), getattr(reference, "buffer"), paired
        )

    def test_unbuffered_binary(self: Self, /) -> None:
        mode: str
        ref: IO[str] | IO[bytes]
        sim: IO[str] | IO[bytes]
        for mode in ("rb", "wb", "ab", "xb", "r+b", "w+b", "a+b", "x+b"):
            with self.subTest(mode=mode), self.streams(mode, 0) as (sim, ref):
                self.check_raw(sim, ref)
                sim.close()
                ref.close()
                self.check_raw(sim, ref)
                self.assertTrue(sim.closed)

    def test_buffered_binary(self: Self, /) -> None:
        mode: str
        for mode in ("rb", "wb", "ab", "xb", "r+b", "w+b", "a+b", "x+b"):
            self._check_buffered_binary_mode(mode)

    def _check_buffered_binary_mode(self: Self, /, mode: str) -> None:
        ref: IO[str] | IO[bytes]
        shared: bool
        sim: IO[str] | IO[bytes]
        for shared in (False, True) if "+" in mode else (False,):
            with (
                self.subTest(mode=mode, shared=shared),
                self.streams(mode, shared=shared) as (sim, ref),
            ):
                self.check_buffered(sim, ref, "+" in mode and not shared)
                sim.close()
                ref.close()
                self.check_buffered(sim, ref, "+" in mode and not shared)
                self.assertTrue(sim.closed)

    def test_native_text(self: Self, /) -> None:
        mode: str
        for mode in ("r", "w", "a", "x", "r+", "w+", "a+", "x+"):
            self._check_native_text_mode(mode)

    def _check_native_text_mode(self: Self, /, mode: str) -> None:
        ref: IO[str] | IO[bytes]
        shared: bool
        sim: IO[str] | IO[bytes]
        for shared in (False, True) if "+" in mode else (False,):
            with (
                self.subTest(mode=mode, shared=shared),
                self.streams(mode, shared=shared) as (sim, ref),
            ):
                self.check_text(sim, ref, "+" in mode and not shared)
                sim.close()
                ref.close()
                self.check_text(sim, ref, "+" in mode and not shared)
                self.assertTrue(sim.closed)

    def test_raw_name_propagates(self: Self, /) -> None:
        mode: str
        ref: IO[str] | IO[bytes]
        sim: IO[str] | IO[bytes]
        for mode in ("rb", "wb", "r+b", "r", "w", "r+"):
            with (
                self.subTest(mode=mode),
                self.streams(mode, shared=True) as (sim, ref),
            ):
                self._check_raw_name_propagates(sim, mode)
                self._check_raw_name_propagates(ref, mode)

    def _check_raw_name_propagates(
        self: Self, /, stream: IO[str] | IO[bytes], mode: str
    ) -> None:
        buffered: IO[str] | IO[bytes]
        original: object
        raw: Any
        buffered = stream if "b" in mode else getattr(stream, "buffer")
        raw = getattr(buffered, "raw")
        original = raw.name
        try:
            raw.name = "changed"
            self.assertEqual(buffered.name, "changed")
            self.assertEqual(getattr(stream, "name"), "changed")
            del raw.name
            with self.assertRaises(AttributeError):
                getattr(buffered, "name")
            with self.assertRaises(AttributeError):
                getattr(stream, "name")
        finally:
            raw.name = original

    def check_text_only(self: Self, /, stream: object, duplex: bool) -> None:
        attribute: str
        self.assertEqual(getattr(stream, "name"), "-")
        self.check_mutable(stream, "mode")
        for attribute in ("name", "closed", "newlines"):
            self.check_read_only(stream, attribute)
        if duplex:
            for attribute in (
                "encoding",
                "errors",
                "buffer",
                "line_buffering",
                "write_through",
            ):
                self.check_unavailable(
                    stream, attribute, io.UnsupportedOperation
                )
        else:
            for attribute in ("encoding", "errors", "line_buffering"):
                self.check_read_only(stream, attribute)
            self.check_unavailable(stream, "buffer", AttributeError)

    def test_text_only(self: Self, /) -> None:
        mode: str
        for mode in ("r", "w", "r+"):
            self._check_text_only_mode(mode)

    def _check_text_only_mode(self: Self, /, mode: str) -> None:
        shared: bool
        write_through: bool
        for shared in (False, True) if "+" in mode else (False,):
            for write_through in (False, True):
                self._check_text_only_case(mode, shared, write_through)

    def _check_text_only_case(
        self: Self, /, mode: str, shared: bool, enabled: bool
    ) -> None:
        closed: bool
        dst: io.StringIO
        duplex: bool
        kind: type[io.StringIO]
        src: io.StringIO
        stream: IO[str] | IO[bytes]
        kind = TextOnlyWithWriteThrough if enabled else io.StringIO
        duplex = "+" in mode and not shared
        with (
            self.subTest(mode=mode, shared=shared, write_through=enabled),
            kind("abc\n") as src,
            kind() as dst,
            patch.multiple(sys, stdin=src, stdout=src if shared else dst),
            open_arg("-", mode) as stream,
        ):
            for closed in (False, True):
                self._check_text_only_state(
                    stream, mode, duplex, enabled, closed
                )
            self.assertFalse(src.closed)
            self.assertFalse(dst.closed)

    def _check_text_only_state(
        self: Self,
        /,
        stream: IO[str] | IO[bytes],
        mode: str,
        duplex: bool,
        write_through: bool,
        closed: bool,
    ) -> None:
        if closed:
            stream.close()
        self.assertIs(stream.closed, closed)
        self.assertEqual(stream.mode, mode)
        self.check_text_only(stream, duplex)
        if write_through and not duplex:
            self.assertIs(getattr(stream, "write_through"), True)
            self.check_read_only(stream, "write_through")
        else:
            self.check_unavailable(
                stream, "write_through", io.UnsupportedOperation
            )

    def test_mixed_text_and_binary_endpoints(self: Self, /) -> None:
        text_input: bool
        for text_input in (False, True):
            self._check_mixed_text_and_binary_endpoints(text_input)

    def _check_mixed_text_and_binary_endpoints(
        self: Self, /, text_input: bool
    ) -> None:
        binary: io.TextIOWrapper
        stdin: io.StringIO | io.TextIOWrapper
        stdout: io.StringIO | io.TextIOWrapper
        stream: IO[str] | IO[bytes]
        text: io.StringIO
        with (
            self.subTest(text_input=text_input),
            io.StringIO("abc\n") as text,
            io.TextIOWrapper(io.BytesIO(b"abc\n")) as binary,
        ):
            stdin = text if text_input else binary
            stdout = binary if text_input else text
            with (
                patch.multiple(sys, stdin=stdin, stdout=stdout),
                open_arg("-", "r+") as stream,
            ):
                self.assertIs(stream.closed, False)
                self.check_text_only(stream, duplex=True)
                stream.close()
                self.assertIs(stream.closed, True)
                self.check_text_only(stream, duplex=True)
                self.assertFalse(text.closed)
                self.assertFalse(binary.closed)


if __name__ == "__main__":
    unittest.main()
