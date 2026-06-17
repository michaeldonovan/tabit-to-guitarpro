from __future__ import annotations

import pytest

from tabit_to_gp.diagnostics import (
    DiagnosticArea,
    DiagnosticBag,
    DiagnosticSeverity,
    fatal_ambiguity,
    unsupported_detail_warning,
)
from tabit_to_gp.errors import FatalConversionError
from tabit_to_gp.tbt.model import (
    Beat,
    FrettedNote,
    Measure,
    PercussionNote,
    Position,
    Song,
    SongMetadata,
    TempoChange,
    TimeSignature,
    Track,
    TrackKind,
    Tuning,
)


def test_representative_fretted_song_model() -> None:
    tuning = Tuning(name="Open C", pitches=(67, 64, 60, 55, 48, 36))
    note = FrettedNote(position=Position(string=2, fret=3), velocity=96)
    beat = Beat(duration="quarter", events=(note,))
    measure = Measure(beats=(beat,), time_signature=TimeSignature(4, 4))
    track = Track(name="Guitar", tuning=tuning, measures=(measure,))
    song = Song(
        metadata=SongMetadata(title="Vile", artist="Example"),
        tracks=(track,),
        tempo_changes=(TempoChange(bpm=120),),
        time_signatures=(TimeSignature(4, 4),),
    )

    assert song.metadata.title == "Vile"
    assert song.tracks[0].kind is TrackKind.FRETTED
    assert song.tracks[0].tuning == tuning
    assert song.tracks[0].measures[0].beats[0].events == (note,)
    assert song.tempo_changes[0].bpm == 120


def test_tuning_rejects_invalid_midi_pitches() -> None:
    with pytest.raises(ValueError, match="valid MIDI notes"):
        Tuning(pitches=(128, 64, 59))


def test_model_supports_percussion_tracks_and_events() -> None:
    kick = PercussionNote(key="kick", midi_note=36)
    snare = PercussionNote(key="snare", midi_note=38)
    track = Track(
        name="Drums",
        kind=TrackKind.PERCUSSION,
        channel=10,
        measures=(Measure(beats=(Beat(duration="eighth", events=(kick, snare)),)),),
    )

    assert track.is_percussion
    assert track.tuning is None
    assert track.measures[0].beats[0].events == (kick, snare)


def test_warning_diagnostics_are_non_fatal_safe_unsupported_details() -> None:
    warning = unsupported_detail_warning(
        "UNSUPPORTED_LYRIC",
        "Lyrics are not converted yet but notes and timing are unaffected.",
        location="track 1 measure 1",
    )
    bag = DiagnosticBag()
    bag.add(warning)
    song = Song(diagnostics=(warning,))

    assert warning.severity is DiagnosticSeverity.WARNING
    assert warning.area is DiagnosticArea.UNSUPPORTED_DETAIL
    assert warning.is_warning
    assert not warning.is_fatal
    assert bag.warnings == [warning]
    assert not bag.has_fatal
    assert song.warnings == (warning,)
    assert song.fatals == ()


@pytest.mark.parametrize(
    "area",
    [
        DiagnosticArea.NOTES,
        DiagnosticArea.TIMING,
        DiagnosticArea.TRACKS,
        DiagnosticArea.PERCUSSION,
        DiagnosticArea.TEMPO,
        DiagnosticArea.TIME_SIGNATURE,
        DiagnosticArea.TUNING,
    ],
)
def test_required_musical_ambiguity_is_fatal(area: DiagnosticArea) -> None:
    fatal = fatal_ambiguity(
        "AMBIGUOUS_CONTENT",
        f"Cannot prove {area.value}; refusing to guess.",
        area=area,
    )

    assert fatal.severity is DiagnosticSeverity.FATAL
    assert fatal.area is area
    assert fatal.is_fatal
    assert not fatal.is_warning
    assert FatalConversionError(fatal).diagnostic == fatal


def test_fatal_ambiguity_rejects_safe_warning_area() -> None:
    with pytest.raises(ValueError, match="not a fatal ambiguity area"):
        fatal_ambiguity(
            "BAD_FATAL",
            "Unsupported visual detail should be a warning, not fatal ambiguity.",
            area=DiagnosticArea.UNSUPPORTED_DETAIL,
        )


def test_fatal_conversion_error_requires_fatal_diagnostic() -> None:
    warning = unsupported_detail_warning("SAFE", "Safe unsupported detail")

    with pytest.raises(ValueError, match="requires a fatal diagnostic"):
        FatalConversionError(warning)
