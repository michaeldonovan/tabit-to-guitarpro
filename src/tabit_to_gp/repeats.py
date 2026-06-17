"""Neutral-model repeat inference and collapse transformations."""

from __future__ import annotations

from dataclasses import dataclass, replace

from tabit_to_gp.tbt.model import FrettedNote, Measure, Song, Track


_MISSING_MEASURE = object()


@dataclass(frozen=True, slots=True)
class RepeatCandidate:
    """An adjacent repeated phrase that can be represented with repeat markers."""

    start: int
    length: int
    count: int


def infer_repeats(song: Song) -> Song:
    """Infer exact adjacent repeated phrases and collapse duplicate copies."""

    if not song.tracks:
        return song

    columns = _measure_columns(song)
    candidates = _find_candidates(song, columns)
    if not candidates:
        return song
    return _apply_candidates(song, candidates)


def _measure_columns(song: Song) -> tuple[tuple[object, ...], ...]:
    measure_count = max(len(track.measures) for track in song.tracks)
    columns: list[tuple[object, ...]] = []
    for index in range(measure_count):
        columns.append(
            tuple(
                _measure_signature(track.measures[index]) if index < len(track.measures) else _MISSING_MEASURE
                for track in song.tracks
            )
        )
    return tuple(columns)


def _measure_signature(measure: Measure) -> tuple[object, ...]:
    return (measure.time_signature, measure.beats)


def _has_repeat_metadata(measure: Measure) -> bool:
    return measure.repeat_start or measure.repeat_end or bool(measure.repeat_endings)


def _region_has_existing_repeats(song: Song, start: int, end: int) -> bool:
    for track in song.tracks:
        for measure in track.measures[start:end]:
            if _has_repeat_metadata(measure):
                return True
    return False


def _region_has_tie_boundary(song: Song, start: int, end: int) -> bool:
    for track in song.tracks:
        for measure in track.measures[start:end]:
            for beat in measure.beats:
                if any(isinstance(event, FrettedNote) and event.tied for event in beat.events):
                    return True
    return False


def _find_repeat_at(song: Song, columns: tuple[tuple[object, ...], ...], start: int) -> RepeatCandidate | None:
    best: RepeatCandidate | None = None
    max_length = (len(columns) - start) // 2
    for length in range(2, max_length + 1):
        phrase = columns[start : start + length]
        if phrase != columns[start + length : start + 2 * length]:
            continue

        count = 2
        next_start = start + 2 * length
        while phrase == columns[next_start : next_start + length]:
            count += 1
            next_start += length

        end = start + length * count
        if _region_has_existing_repeats(song, start, end):
            continue
        if _region_has_tie_boundary(song, start, end):
            continue

        candidate = RepeatCandidate(start=start, length=length, count=count)
        if best is None:
            best = candidate
            continue

        removed = candidate.length * (candidate.count - 1)
        best_removed = best.length * (best.count - 1)
        if removed > best_removed or (removed == best_removed and candidate.length > best.length):
            best = candidate
    return best


def _find_candidates(song: Song, columns: tuple[tuple[object, ...], ...]) -> tuple[RepeatCandidate, ...]:
    candidates: list[RepeatCandidate] = []
    start = 0
    while start < len(columns):
        candidate = _find_repeat_at(song, columns, start)
        if candidate is None:
            start += 1
            continue
        candidates.append(candidate)
        start += candidate.length * candidate.count
    return tuple(candidates)


def _apply_candidates(song: Song, candidates: tuple[RepeatCandidate, ...]) -> Song:
    transformed_tracks: list[Track] = []
    for track in song.tracks:
        measures: list[Measure] = []
        source_index = 0
        for candidate in candidates:
            measures.extend(track.measures[source_index : candidate.start])
            retained = list(track.measures[candidate.start : candidate.start + candidate.length])
            if retained:
                retained[0] = replace(retained[0], repeat_start=True)
                retained[-1] = replace(retained[-1], repeat_end=True, repeat_count=candidate.count)
            measures.extend(retained)
            source_index = candidate.start + candidate.length * candidate.count
        measures.extend(track.measures[source_index:])
        transformed_tracks.append(replace(track, measures=tuple(measures)))
    return replace(song, tracks=tuple(transformed_tracks))


__all__ = ["RepeatCandidate", "infer_repeats"]
