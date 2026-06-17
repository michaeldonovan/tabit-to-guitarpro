"""Diagnostics contract for safe conversion decisions.

Warnings are reserved for details that can be preserved elsewhere or safely
ignored without changing required musical content. Fatal diagnostics mark
ambiguity in notes, timing, tracks, percussion, tempo, time signature, or
tuning where conversion must stop rather than guess.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class DiagnosticSeverity(str, Enum):
    """Whether a diagnostic is safe to report or must stop conversion."""

    WARNING = "warning"
    FATAL = "fatal"


class DiagnosticArea(str, Enum):
    """Musical area affected by a diagnostic."""

    METADATA = "metadata"
    UNSUPPORTED_DETAIL = "unsupported-detail"
    NOTES = "notes"
    TIMING = "timing"
    TRACKS = "tracks"
    PERCUSSION = "percussion"
    TEMPO = "tempo"
    TIME_SIGNATURE = "time-signature"
    TUNING = "tuning"


FATAL_AMBIGUITY_AREAS: frozenset[DiagnosticArea] = frozenset(
    {
        DiagnosticArea.NOTES,
        DiagnosticArea.TIMING,
        DiagnosticArea.TRACKS,
        DiagnosticArea.PERCUSSION,
        DiagnosticArea.TEMPO,
        DiagnosticArea.TIME_SIGNATURE,
        DiagnosticArea.TUNING,
    }
)


@dataclass(frozen=True)
class Diagnostic:
    """A warning or fatal diagnostic produced during conversion."""

    code: str
    message: str
    severity: DiagnosticSeverity = DiagnosticSeverity.WARNING
    area: DiagnosticArea = DiagnosticArea.UNSUPPORTED_DETAIL
    location: str | None = None

    @property
    def is_warning(self) -> bool:
        """Return whether this diagnostic is non-fatal."""

        return self.severity is DiagnosticSeverity.WARNING

    @property
    def is_fatal(self) -> bool:
        """Return whether this diagnostic must stop conversion."""

        return self.severity is DiagnosticSeverity.FATAL


def unsupported_detail_warning(
    code: str,
    message: str,
    *,
    location: str | None = None,
) -> Diagnostic:
    """Create a warning for safe unsupported non-musical detail."""

    return Diagnostic(
        code=code,
        message=message,
        severity=DiagnosticSeverity.WARNING,
        area=DiagnosticArea.UNSUPPORTED_DETAIL,
        location=location,
    )


def fatal_ambiguity(
    code: str,
    message: str,
    *,
    area: DiagnosticArea,
    location: str | None = None,
) -> Diagnostic:
    """Create a fatal diagnostic for ambiguous required musical content."""

    if area not in FATAL_AMBIGUITY_AREAS:
        msg = f"{area.value!r} is not a fatal ambiguity area"
        raise ValueError(msg)
    return Diagnostic(
        code=code,
        message=message,
        severity=DiagnosticSeverity.FATAL,
        area=area,
        location=location,
    )


@dataclass(slots=True)
class DiagnosticBag:
    """Mutable collection of diagnostics for a conversion attempt."""

    diagnostics: list[Diagnostic] = field(default_factory=list)

    def add(self, diagnostic: Diagnostic) -> Diagnostic:
        """Add and return a diagnostic."""

        self.diagnostics.append(diagnostic)
        return diagnostic

    @property
    def warnings(self) -> list[Diagnostic]:
        """Return non-fatal diagnostics."""

        return [diagnostic for diagnostic in self.diagnostics if diagnostic.is_warning]

    @property
    def fatals(self) -> list[Diagnostic]:
        """Return fatal diagnostics."""

        return [diagnostic for diagnostic in self.diagnostics if diagnostic.is_fatal]

    @property
    def has_fatal(self) -> bool:
        """Return whether any fatal diagnostic is present."""

        return any(diagnostic.is_fatal for diagnostic in self.diagnostics)



__all__ = [
    "Diagnostic",
    "DiagnosticArea",
    "DiagnosticBag",
    "DiagnosticSeverity",
    "FATAL_AMBIGUITY_AREAS",
    "fatal_ambiguity",
    "unsupported_detail_warning",
]
