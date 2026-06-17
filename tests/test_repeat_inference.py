from __future__ import annotations

from tabit_to_gp.repeats import infer_repeats
from tabit_to_gp.tbt.model import Beat, FrettedNote, Measure, Position, Song, TimeSignature, Track


def _beat(fret: int, *, tied: bool = False) -> Beat:
    return Beat("quarter", events=(FrettedNote(Position(1, fret), tied=tied),))


def _measure(fret: int, *, time_signature: TimeSignature | None = None, tied: bool = False) -> Measure:
    return Measure(beats=(_beat(fret, tied=tied),), time_signature=time_signature)


def _song(measures: tuple[Measure, ...]) -> Song:
    return Song(tracks=(Track(name="Guitar", measures=measures),))


def test_infer_repeats_does_not_collapse_one_measure_phrase() -> None:
    song = _song((_measure(1), _measure(1)))

    transformed = infer_repeats(song)

    measures = transformed.tracks[0].measures
    assert len(measures) == 2
    assert not any(measure.repeat_start or measure.repeat_end for measure in measures)


def test_infer_repeats_collapses_two_measure_phrase() -> None:
    transformed = infer_repeats(_song((_measure(1), _measure(2), _measure(1), _measure(2))))

    measures = transformed.tracks[0].measures
    assert len(measures) == 2
    assert measures[0].repeat_start
    assert not measures[0].repeat_end
    assert not measures[1].repeat_start
    assert measures[1].repeat_end
    assert measures[1].repeat_count == 2


def test_infer_repeats_collapses_three_copies() -> None:
    transformed = infer_repeats(_song((_measure(1), _measure(2), _measure(1), _measure(2), _measure(1), _measure(2))))

    measures = transformed.tracks[0].measures
    assert len(measures) == 2
    assert measures[0].repeat_start
    assert measures[1].repeat_end
    assert measures[1].repeat_count == 3


def test_infer_repeats_does_not_collapse_non_adjacent_repetition() -> None:
    song = _song((_measure(1), _measure(2), _measure(3), _measure(1), _measure(2)))

    transformed = infer_repeats(song)

    measures = transformed.tracks[0].measures
    assert len(measures) == 5
    assert not any(measure.repeat_start or measure.repeat_end for measure in measures)


def test_infer_repeats_requires_all_tracks_to_match() -> None:
    song = Song(
        tracks=(
            Track(name="Guitar", measures=(_measure(1), _measure(1))),
            Track(name="Bass", measures=(_measure(1), _measure(2))),
        )
    )

    assert infer_repeats(song) == song


def test_infer_repeats_requires_matching_time_signatures() -> None:
    song = _song(
        (
            _measure(1, time_signature=TimeSignature(4, 4)),
            _measure(1, time_signature=TimeSignature(3, 4)),
        )
    )

    assert infer_repeats(song) == song


def test_infer_repeats_preserves_existing_repeat_regions() -> None:
    song = _song(
        (
            Measure(beats=(_beat(1),), repeat_start=True),
            _measure(1),
        )
    )

    assert infer_repeats(song) == song


def test_infer_repeats_skips_tied_notes_conservatively() -> None:
    song = _song((_measure(1, tied=True), _measure(1, tied=True)))

    assert infer_repeats(song) == song
