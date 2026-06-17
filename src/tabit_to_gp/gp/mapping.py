"""Mapping helpers between the neutral model and PyGuitarPro."""

from __future__ import annotations

from tabit_to_gp.diagnostics import DiagnosticArea, fatal_ambiguity
from tabit_to_gp.errors import FatalConversionError


DURATION_VALUES: dict[str, int] = {
    "whole": 1,
    "half": 2,
    "quarter": 4,
    "eighth": 8,
    "sixteenth": 16,
    "thirty-second": 32,
    "thirty_second": 32,
    "32nd": 32,
    "sixty-fourth": 64,
    "sixty_fourth": 64,
    "64th": 64,
}

DOTTED_DURATION_VALUES: dict[str, int] = {
    "dotted-half": 2,
    "dotted_half": 2,
    "dotted-quarter": 4,
    "dotted_quarter": 4,
    "dotted-eighth": 8,
    "dotted_eighth": 8,
    "dotted-sixteenth": 16,
    "dotted_sixteenth": 16,
}


def duration_value(duration: str) -> int:
    """Return the Guitar Pro duration denominator for a model duration name."""

    normalized = duration.strip().lower()
    if normalized in DOTTED_DURATION_VALUES:
        return DOTTED_DURATION_VALUES[normalized]
    if normalized not in DURATION_VALUES:
        raise FatalConversionError(
            fatal_ambiguity(
                "UNSUPPORTED_DURATION",
                f"Unsupported beat duration {duration!r}; refusing to guess timing.",
                area=DiagnosticArea.TIMING,
            )
        )
    return DURATION_VALUES[normalized]


def is_dotted_duration(duration: str) -> bool:
    """Return whether a model duration name is dotted."""

    normalized = duration.strip().lower()
    if normalized in DOTTED_DURATION_VALUES:
        return True
    if normalized in DURATION_VALUES:
        return False
    duration_value(duration)
    return False


__all__ = ["DOTTED_DURATION_VALUES", "DURATION_VALUES", "duration_value", "is_dotted_duration"]
