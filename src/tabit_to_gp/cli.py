"""Command-line interface for tabit_to_gp."""

from __future__ import annotations

import argparse
from dataclasses import replace
from importlib.metadata import PackageNotFoundError, version
import os
from pathlib import Path
import sys

from tabit_to_gp import __version__
from tabit_to_gp.diagnostics import Diagnostic
from tabit_to_gp.errors import FatalConversionError, tabitToGpError
from tabit_to_gp.tbt.model import Song


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tabit-to-gp",
        description="Convert a Tabit .tbt file to Guitar Pro output.",
    )
    parser.add_argument("input", nargs="?", type=Path, help="Path to a .tbt file")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing output file.",
    )
    parser.add_argument(
        "--no-infer-repeats",
        action="store_true",
        help="Do not infer and collapse repeated phrases that are not marked in the Tabit file.",
    )
    parser.add_argument(
        "--track",
        type=_positive_int,
        metavar="N",
        help="Extract only the 1-based track number N before conversion.",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Show version information and exit.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"tabit-to-gp {_package_version()}")
        return 0

    if args.input is None:
        parser.print_help()
        return 0

    return convert_file(
        args.input,
        force=args.force,
        infer_repeats_enabled=not args.no_infer_repeats,
        track_number=args.track,
    )


def convert_file(
    input_path: Path,
    *,
    force: bool = False,
    infer_repeats_enabled: bool = True,
    track_number: int | None = None,
) -> int:
    """Convert one Tabit file to a sibling GP5 file."""

    from tabit_to_gp.gp.writer import write_gp
    from tabit_to_gp.repeats import infer_repeats
    from tabit_to_gp.tbt.parser import parse_tbt

    output_path = _output_path(input_path, track_number)
    temp_path = output_path.with_name(f".{output_path.name}.tmp")

    if output_path.exists() and not force:
        print(f"error: output exists: {output_path} (use --force to overwrite)", file=sys.stderr)
        return 1

    try:
        document = parse_tbt(input_path)
        _print_warnings(document.warnings)
        if document.song is None:
            print(
                "error: Tabit notes and timing are not decoded yet; no output written.",
                file=sys.stderr,
            )
            return 1

        song = _select_track(document.song, track_number) if track_number is not None else document.song
        song = infer_repeats(song) if infer_repeats_enabled else song
        write_gp(song, temp_path)
        os.replace(temp_path, output_path)
    except FatalConversionError as exc:
        _cleanup_temp(temp_path)
        diagnostic = exc.diagnostic
        location = f" [{diagnostic.location}]" if diagnostic.location else ""
        print(f"error {diagnostic.code}{location}: {diagnostic.message}", file=sys.stderr)
        return 1
    except (OSError, tabitToGpError) as exc:
        _cleanup_temp(temp_path)
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"wrote {output_path}")
    return 0


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def _package_version() -> str:
    try:
        return version("tabit-to-gp")
    except PackageNotFoundError:
        return __version__


def _select_track(song: Song, track_number: int) -> Song:
    if track_number > len(song.tracks):
        plural = "" if len(song.tracks) == 1 else "s"
        raise tabitToGpError(f"track {track_number} does not exist; song has {len(song.tracks)} track{plural}")
    return replace(song, tracks=(song.tracks[track_number - 1],))


def _output_path(input_path: Path, track_number: int | None) -> Path:
    if track_number is None:
        return input_path.with_suffix(".gp5")
    return input_path.with_name(f"{input_path.stem}-track{track_number}.gp5")


def _print_warnings(warnings: list[Diagnostic]) -> None:
    for warning in warnings:
        location = f" [{warning.location}]" if warning.location else ""
        print(f"warning {warning.code}{location}: {warning.message}", file=sys.stderr)


def _cleanup_temp(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    raise SystemExit(main())
