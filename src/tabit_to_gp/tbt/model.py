"""Neutral internal music model used between parsers and writers.

The types in this module intentionally describe musical content rather than
Tabit or Guitar Pro implementation details. Parser-specific uncertainty should
be represented with diagnostics, not guessed into these structures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from tabit_to_gp.diagnostics import Diagnostic


@dataclass(frozen=True, slots=True)
class SongMetadata:
    """Human-readable song metadata independent of source/target formats."""

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    composer: str | None = None
    transcriber: str | None = None
    copyright: str | None = None
    comments: str | None = None


@dataclass(frozen=True, slots=True)
class Tuning:
    """String tuning from highest-pitched string to lowest."""

    pitches: tuple[int, ...]
    name: str | None = None

    def __post_init__(self) -> None:
        if not self.pitches:
            msg = "tuning must contain at least one string pitch"
            raise ValueError(msg)
        if any(pitch < 0 or pitch > 127 for pitch in self.pitches):
            msg = "tuning pitches must be valid MIDI notes"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class TimeSignature:
    """Meter definition beginning at a measure."""

    numerator: int
    denominator: int

    def __post_init__(self) -> None:
        if self.numerator <= 0 or self.denominator <= 0:
            msg = "time signature values must be positive"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class TempoChange:
    """Tempo definition at a musical position."""

    bpm: int
    measure_index: int = 0
    beat_index: int = 0

    def __post_init__(self) -> None:
        if self.bpm <= 0:
            msg = "tempo bpm must be positive"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Position:
    """Fretted instrument note location."""

    string: int
    fret: int

    def __post_init__(self) -> None:
        if self.string <= 0 or self.fret < 0:
            msg = "position requires a 1-based string and non-negative fret"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class FrettedNote:
    """A pitched fretted note event."""

    position: Position
    velocity: int | None = None
    tied: bool = False
    effects: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PercussionNote:
    """A percussion note event addressed by a neutral percussion key."""

    key: str
    velocity: int | None = None
    midi_note: int | None = None

    def __post_init__(self) -> None:
        if not self.key:
            msg = "percussion key must not be empty"
            raise ValueError(msg)


NoteEvent = FrettedNote | PercussionNote


class BeatKind(str, Enum):
    """Beat content kind."""

    NORMAL = "normal"
    REST = "rest"


@dataclass(frozen=True, slots=True)
class Beat:
    """A duration-bearing beat containing zero or more note events."""

    duration: str
    events: tuple[NoteEvent, ...] = ()
    kind: BeatKind = BeatKind.NORMAL
    instrument: int | None = None
    string_effects: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.duration:
            msg = "beat duration must not be empty"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class Measure:
    """A measure on a track."""

    beats: tuple[Beat, ...]
    time_signature: TimeSignature | None = None
    repeat_start: bool = False
    repeat_end: bool = False
    repeat_count: int = 2
    repeat_endings: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if self.repeat_count < 2:
            msg = "repeat_count must be at least 2"
            raise ValueError(msg)


class TrackKind(str, Enum):
    """Instrument family for a track."""

    FRETTED = "fretted"
    PERCUSSION = "percussion"


@dataclass(frozen=True, slots=True)
class Track:
    """A musical track with ordered measures."""

    name: str
    measures: tuple[Measure, ...]
    kind: TrackKind = TrackKind.FRETTED
    tuning: Tuning | None = None
    channel: int | None = None
    instrument: int | None = None

    @property
    def is_percussion(self) -> bool:
        """Return whether this track carries percussion events."""

        return self.kind is TrackKind.PERCUSSION


@dataclass(frozen=True, slots=True)
class Song:
    """Complete neutral song representation."""

    metadata: SongMetadata = field(default_factory=SongMetadata)
    tracks: tuple[Track, ...] = ()
    tempo_changes: tuple[TempoChange, ...] = ()
    time_signatures: tuple[TimeSignature, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()

    @property
    def warnings(self) -> tuple[Diagnostic, ...]:
        """Return non-fatal diagnostics attached to the song."""

        return tuple(diagnostic for diagnostic in self.diagnostics if diagnostic.is_warning)

    @property
    def fatals(self) -> tuple[Diagnostic, ...]:
        """Return fatal diagnostics attached to the song."""

        return tuple(diagnostic for diagnostic in self.diagnostics if diagnostic.is_fatal)


@dataclass(frozen=True, slots=True)
class TbtDocument:
    """Parsed document wrapper retaining source path and neutral model."""

    source_path: Path
    song: Song | None = None
    diagnostics: tuple[Diagnostic, ...] = ()

    @property
    def warnings(self) -> tuple[Diagnostic, ...]:
        """Return non-fatal diagnostics for compatibility with callers."""

        return tuple(diagnostic for diagnostic in self.diagnostics if diagnostic.is_warning)


__all__ = [
    "Beat",
    "BeatKind",
    "FrettedNote",
    "Measure",
    "NoteEvent",
    "PercussionNote",
    "Position",
    "Song",
    "SongMetadata",
    "TbtDocument",
    "TempoChange",
    "TimeSignature",
    "Track",
    "TrackKind",
    "Tuning",
]
