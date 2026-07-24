from __future__ import annotations

from pathlib import Path

import guitarpro
import pytest

from tabit_to_gp.errors import FatalConversionError
from tabit_to_gp.gp.writer import write_gp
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


def test_write_gp_single_track_song_round_trips(tmp_path: Path) -> None:
    song = Song(
        metadata=SongMetadata(title="Vile", artist="Example"),
        tempo_changes=(TempoChange(132),),
        tracks=(
            Track(
                name="Guitar",
                tuning=Tuning((64, 59, 55, 50, 45, 40)),
                measures=(
                    Measure(
                        time_signature=TimeSignature(4, 4),
                        beats=(
                            Beat(
                                "quarter",
                                events=(FrettedNote(Position(string=1, fret=3)),),
                            ),
                        ),
                    ),
                ),
            ),
        ),
    )
    output = tmp_path / "vile.gp5"

    written = write_gp(song, output)
    parsed = guitarpro.parse(output)

    assert written == output
    assert output.stat().st_size > 0
    assert parsed.title == "Vile"
    assert parsed.artist == "Example"
    assert parsed.tempo == 132
    assert len(parsed.tracks) == 1
    assert parsed.tracks[0].name == "Guitar"
    assert [(string.number, string.value) for string in parsed.tracks[0].strings] == [
        (1, 64),
        (2, 59),
        (3, 55),
        (4, 50),
        (5, 45),
        (6, 40),
    ]
    beat = parsed.tracks[0].measures[0].voices[0].beats[0]
    assert beat.duration.value == 4
    assert [(note.string, note.value) for note in beat.notes] == [(1, 3)]


def test_write_gp_multiple_tracks_round_trips(tmp_path: Path) -> None:
    measure = Measure(beats=(Beat("eighth", events=(FrettedNote(Position(2, 5)),)),))
    song = Song(
        tracks=(
            Track(name="Left", measures=(measure,)),
            Track(name="Right", measures=(measure,)),
        )
    )

    write_gp(song, tmp_path / "multi.gp5")
    parsed = guitarpro.parse(tmp_path / "multi.gp5")

    assert [track.name for track in parsed.tracks] == ["Left", "Right"]
    assert parsed.tracks[0].measures[0].voices[0].beats[0].duration.value == 8


def test_write_gp_dotted_duration_round_trips(tmp_path: Path) -> None:
    song = Song(
        tracks=(
            Track(
                name="Guitar",
                measures=(
                    Measure(
                        beats=(
                            Beat(
                                "dotted-quarter",
                                events=(FrettedNote(Position(2, 5)),),
                            ),
                        ),
                    ),
                ),
            ),
        )
    )

    write_gp(song, tmp_path / "dotted.gp5")
    parsed = guitarpro.parse(tmp_path / "dotted.gp5")
    duration = parsed.tracks[0].measures[0].voices[0].beats[0].duration

    assert duration.value == 4
    assert duration.isDotted


def test_write_gp_rejects_unknown_duration(tmp_path: Path) -> None:
    song = Song(
        tracks=(
            Track(
                name="Guitar",
                measures=(Measure(beats=(Beat("mystery"),)),),
            ),
        )
    )

    with pytest.raises(FatalConversionError, match="UNSUPPORTED_DURATION"):
        write_gp(song, tmp_path / "bad.gp5")

    assert not (tmp_path / "bad.gp5").exists()


def test_write_gp_percussion_chord_round_trips(tmp_path: Path) -> None:
    song = Song(
        tracks=(
            Track(
                name="Drums",
                kind=TrackKind.PERCUSSION,
                measures=(
                    Measure(
                        beats=(
                            Beat(
                                "sixteenth",
                                events=(
                                    PercussionNote(key="kick", midi_note=35),
                                    PercussionNote(key="snare", midi_note=38),
                                ),
                            ),
                        ),
                    ),
                ),
            ),
        )
    )

    write_gp(song, tmp_path / "drums.gp5")
    parsed = guitarpro.parse(tmp_path / "drums.gp5")

    assert parsed.tracks[0].isPercussionTrack
    notes = parsed.tracks[0].measures[0].voices[0].beats[0].notes
    assert [(note.string, note.value) for note in notes] == [(1, 35), (2, 38)]


def test_write_gp_pull_off_note_effect_round_trips(tmp_path: Path) -> None:
    song = Song(
        tracks=(
            Track(
                name="Guitar",
                measures=(
                    Measure(
                        beats=(
                            Beat(
                                "quarter",
                                events=(FrettedNote(Position(2, 5), effects=("pull_off",)),),
                            ),
                        ),
                    ),
                ),
            ),
        )
    )

    write_gp(song, tmp_path / "pull-off.gp5")
    parsed = guitarpro.parse(tmp_path / "pull-off.gp5")
    note = parsed.tracks[0].measures[0].voices[0].beats[0].notes[0]

    assert note.effect.hammer


def test_write_gp_orphaned_string_effects_round_trip_as_beat_effects(tmp_path: Path) -> None:
    song = Song(
        tracks=(
            Track(
                name="Guitar",
                measures=(
                    Measure(
                        beats=(
                            Beat("quarter", string_effects=("pull_off_marker", "whammy_bar")),
                        ),
                    ),
                ),
            ),
        )
    )

    write_gp(song, tmp_path / "string-effects.gp5")
    parsed = guitarpro.parse(tmp_path / "string-effects.gp5")
    beat = parsed.tracks[0].measures[0].voices[0].beats[0]

    assert beat.text == "p w"
    assert beat.effect.tremoloBar is not None
    assert beat.effect.tremoloBar.type is guitarpro.BendType.dip


def test_write_gp_repeats_round_trip(tmp_path: Path) -> None:
    song = Song(
        tracks=(
            Track(
                name="Guitar",
                measures=(
                    Measure(beats=(Beat("quarter"),), repeat_start=True),
                    Measure(beats=(Beat("quarter"),), repeat_end=True, repeat_endings=(1,)),
                ),
            ),
        )
    )

    write_gp(song, tmp_path / "repeats.gp5")
    parsed = guitarpro.parse(tmp_path / "repeats.gp5")

    assert parsed.measureHeaders[0].isRepeatOpen
    assert parsed.measureHeaders[1].repeatClose == 2
    assert parsed.measureHeaders[1].repeatAlternative == 1


def test_write_gp_repeat_count_round_trips(tmp_path: Path) -> None:
    song = Song(
        tracks=(
            Track(
                name="Guitar",
                measures=(
                    Measure(beats=(Beat("quarter"),), repeat_start=True),
                    Measure(beats=(Beat("quarter"),), repeat_end=True, repeat_count=3),
                ),
            ),
        )
    )

    write_gp(song, tmp_path / "repeat-count.gp5")
    parsed = guitarpro.parse(tmp_path / "repeat-count.gp5")

    assert parsed.measureHeaders[0].isRepeatOpen
    assert parsed.measureHeaders[1].repeatClose == 3


def test_write_gp_rejects_later_tempo_change(tmp_path: Path) -> None:
    song = Song(
        tempo_changes=(TempoChange(120), TempoChange(144, measure_index=1)),
        tracks=(Track(name="Guitar", measures=(Measure(beats=(Beat("quarter"),)),)),),
    )

    with pytest.raises(FatalConversionError, match="UNSUPPORTED_TEMPO_CHANGE"):
        write_gp(song, tmp_path / "tempo.gp5")


def test_write_gp_rejects_single_later_tempo_change(tmp_path: Path) -> None:
    song = Song(
        tempo_changes=(TempoChange(144, measure_index=1),),
        tracks=(Track(name="Guitar", measures=(Measure(beats=(Beat("quarter"),)),)),),
    )

    with pytest.raises(FatalConversionError, match="UNSUPPORTED_TEMPO_CHANGE"):
        write_gp(song, tmp_path / "tempo.gp5")
