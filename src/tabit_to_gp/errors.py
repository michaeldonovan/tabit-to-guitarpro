"""Error types for tabit_to_gp."""

from __future__ import annotations

from .diagnostics import Diagnostic


class tabitToGpError(Exception):
    """Base package error."""


class FatalConversionError(tabitToGpError):
    """Raised when required musical content is too ambiguous to convert."""

    def __init__(self, diagnostic: Diagnostic) -> None:
        if not diagnostic.is_fatal:
            msg = "FatalConversionError requires a fatal diagnostic"
            raise ValueError(msg)
        self.diagnostic = diagnostic
        super().__init__(f"{diagnostic.code}: {diagnostic.message}")


__all__ = [
    "FatalConversionError",
    "tabitToGpError",
]
