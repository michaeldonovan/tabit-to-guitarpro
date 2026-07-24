"""Map native TabIt JSON into the neutral song model."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from tabit_to_gp.diagnostics import Diagnostic, DiagnosticArea, fatal_ambiguity, unsupported_detail_warning
from tabit_to_gp.errors import FatalConversionError

from .model import (
    Beat,
    BeatKind,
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


OPEN_STRING_TO_MIDI_NOTE_LOW_TO_HIGH = {
    1: (40,),
    2: (40, 45),
    3: (40, 45, 50),
    4: (40, 45, 50, 55),
    5: (40, 45, 50, 55, 59),
    6: (40, 45, 50, 55, 59, 64),
    7: (40, 45, 50, 55, 59, 64, 0),
    8: (40, 45, 50, 55, 59, 64, 0, 0),
}
NOTE_VALUE_BASE = 0x80
MUTED = 0x11
STOPPED = 0x12
SIXTEENTH_SPACES_PER_QUARTER = 4
STRING_EFFECTS = {
    ord("("): "soft",
    ord("/"): "slide_into_from_below",
    ord("p"): "pull_off",
}
BEAT_STRING_EFFECTS = {
    ord("p"): "pull_off_marker",
    ord("w"): "whammy_bar",
}
SUPPORTED_STRING_EFFECT_VALUES = {*STRING_EFFECTS, *BEAT_STRING_EFFECTS}
TRACK_EFFECT_TEMPO = 3


def song_from_tabit_json(data: dict[str, Any]) -> Song:
    """Convert native adapter JSON into a neutral song model."""

    if data.get("versionNumber") != 0x6F:
        _fatal(
            "UNSUPPORTED_TBT_VERSION",
            f"Only TabIt 1.6 / version 0x6f is mapped currently; got {data.get('versionNumber')!r}.",
            DiagnosticArea.TRACKS,
        )

    header = data["header"]
    metadata = data["metadata"]
    body = data["body"]
    space_count = _required_int(header, "spaceCount")
    diagnostics: list[Diagnostic] = []
    tempo_changes = _tempo_changes(data, diagnostics)
    boundaries = _measure_boundaries(body.get("barLines", []), space_count)
    repeats = _measure_repeats(body.get("barLines", []), boundaries, space_count)

    tracks = tuple(
        _track_from_json(index, track_metadata, body["tracks"][index], boundaries, repeats, space_count, diagnostics)
        for index, track_metadata in enumerate(metadata["tracks"])
    )

    return Song(
        metadata=SongMetadata(
            title=metadata.get("title") or None,
            artist=metadata.get("artist") or None,
            album=metadata.get("album") or None,
            transcriber=metadata.get("transcribedBy") or None,
            comments=metadata.get("comment") or None,
        ),
        tracks=tracks,
        tempo_changes=tuple(tempo_changes),
        time_signatures=tuple(_time_signature_for_span(end - start) for start, end in _spans(boundaries)),
        diagnostics=tuple(diagnostics),
    )


def _track_from_json(
    index: int,
    metadata: dict[str, Any],
    body_track: dict[str, Any],
    boundaries: tuple[int, ...],
    repeats: dict[int, dict[str, Any]],
    space_count: int,
    diagnostics: list[Diagnostic],
) -> Track:
    string_count = _required_int(metadata, "stringCount")
    if string_count <= 0 or string_count > 8:
        _fatal("UNSUPPORTED_STRING_COUNT", f"Unsupported string count: {string_count}.", DiagnosticArea.TUNING)
    is_drums = bool(metadata.get("drums"))

    note_maps = {entry["space"]: entry["values"] for entry in body_track.get("notes", [])}
    _reject_unsupported_effects(body_track.get("notes", []), index=index, string_count=string_count)

    beats = (
        _percussion_beats(metadata, note_maps, space_count)
        if is_drums
        else _fretted_beats(metadata, note_maps, space_count)
    )
    measures = tuple(
        Measure(
            beats=_measure_beats(beats[start:end], coalesce_sustains=not is_drums),
            time_signature=_time_signature_for_span(end - start),
            repeat_start=bool(repeats.get(measure_index, {}).get("start")),
            repeat_end=bool(repeats.get(measure_index, {}).get("end")),
            repeat_endings=tuple(repeats.get(measure_index, {}).get("endings", ())),
        )
        for measure_index, (start, end) in enumerate(_spans(boundaries))
    )

    return Track(
        name=f"Track {index + 1}",
        measures=measures,
        kind=TrackKind.PERCUSSION if is_drums else TrackKind.FRETTED,
        tuning=None if is_drums else _tuning(metadata, string_count),
        channel=_channel(metadata),
        instrument=_instrument(metadata),
    )


def _fretted_beats(metadata: dict[str, Any], note_maps: dict[int, list[int]], space_count: int) -> tuple[Beat, ...]:
    string_count = _required_int(metadata, "stringCount")
    dont_let_ring = bool(_required_int(metadata, "cleanGuitar") & 0b10000000)
    current: list[int | None] = [None] * string_count
    beats: list[Beat] = []

    for space in range(space_count):
        values = note_maps.get(space, [0] * 20)
        next_state: list[int | None] = list(current)
        started = [False] * string_count

        if dont_let_ring and any(values[string] != 0 for string in range(string_count)):
            next_state = [None for _ in range(string_count)]
            for string in range(string_count):
                value = values[string]
                if value >= NOTE_VALUE_BASE:
                    next_state[string] = value - NOTE_VALUE_BASE
                    started[string] = True
                elif value == MUTED:
                    _fatal("UNSUPPORTED_MUTED_NOTE", "Muted TabIt notes are not mapped yet.", DiagnosticArea.NOTES)
                elif value not in (0, STOPPED):
                    _fatal("UNKNOWN_NOTE_VALUE", f"Unknown TabIt note value {value}.", DiagnosticArea.NOTES)
        else:
            for string in range(string_count):
                value = values[string]
                if value == 0:
                    continue
                if value >= NOTE_VALUE_BASE:
                    next_state[string] = value - NOTE_VALUE_BASE
                    started[string] = True
                elif value == STOPPED:
                    next_state[string] = None
                elif value == MUTED:
                    _fatal("UNSUPPORTED_MUTED_NOTE", "Muted TabIt notes are not mapped yet.", DiagnosticArea.NOTES)
                else:
                    _fatal("UNKNOWN_NOTE_VALUE", f"Unknown TabIt note value {value}.", DiagnosticArea.NOTES)

        events: list[FrettedNote] = []
        for string, fret in enumerate(next_state):
            if fret is None:
                continue
            effect = _effect_for_string(values, string) if started[string] else None
            events.append(
                FrettedNote(
                    Position(string=string_count - string, fret=fret),
                    tied=not started[string],
                    velocity=64 if effect == "soft" else None,
                    effects=(effect,) if effect else (),
                )
            )
        beat_events = tuple(events)
        string_effects = _beat_string_effects(values, started, string_count)
        beats.append(
            Beat(
                "sixteenth",
                events=beat_events,
                kind=BeatKind.NORMAL if beat_events else BeatKind.REST,
                instrument=_instrument_change(values),
                string_effects=string_effects,
            )
        )
        current = next_state

    return tuple(beats)


def _percussion_beats(metadata: dict[str, Any], note_maps: dict[int, list[int]], space_count: int) -> tuple[Beat, ...]:
    string_count = _required_int(metadata, "stringCount")
    beats: list[Beat] = []
    for space in range(space_count):
        values = note_maps.get(space, [0] * 20)
        events: list[PercussionNote] = []
        for string in range(string_count):
            value = values[string]
            if value >= NOTE_VALUE_BASE:
                midi_note = _midi_note(metadata, string, value - NOTE_VALUE_BASE)
                events.append(PercussionNote(key=f"midi-{midi_note}", midi_note=midi_note))
            elif value in (0, STOPPED):
                continue
            elif value == MUTED:
                _fatal("UNSUPPORTED_MUTED_NOTE", "Muted TabIt drum notes are not mapped yet.", DiagnosticArea.PERCUSSION)
            else:
                _fatal("UNKNOWN_PERCUSSION_VALUE", f"Unknown TabIt drum value {value}.", DiagnosticArea.PERCUSSION)
        beats.append(
            Beat(
                "sixteenth",
                events=tuple(events),
                kind=BeatKind.NORMAL if events else BeatKind.REST,
                instrument=_instrument_change(values),
            )
        )
    return tuple(beats)


def _measure_beats(beats: tuple[Beat, ...], *, coalesce_sustains: bool) -> tuple[Beat, ...]:
    coalesced: list[Beat] = []
    index = 0
    while index < len(beats):
        beat = beats[index]
        run_length = 1
        while index + run_length < len(beats) and _can_extend_run(
            beat,
            beats[index + run_length],
            coalesce_sustains=coalesce_sustains,
        ):
            run_length += 1

        coalesced.extend(_beats_for_run(beat, run_length))
        index += run_length
    return tuple(coalesced)


def _can_extend_run(first: Beat, candidate: Beat, *, coalesce_sustains: bool) -> bool:
    if first.duration != "sixteenth" or candidate.duration != "sixteenth":
        return False
    if first.instrument is not None or candidate.instrument is not None:
        return False
    if first.string_effects or candidate.string_effects:
        return False
    if first.kind is BeatKind.REST and candidate.kind is BeatKind.REST:
        return True
    if not coalesce_sustains or first.kind is not BeatKind.NORMAL or candidate.kind is not BeatKind.NORMAL:
        return False
    if _note_positions(first.events) != _note_positions(candidate.events):
        return False
    return all(isinstance(event, FrettedNote) and event.tied for event in candidate.events)


def _note_positions(events: tuple[Any, ...]) -> tuple[tuple[int, int], ...] | None:
    positions: list[tuple[int, int]] = []
    for event in events:
        if not isinstance(event, FrettedNote):
            return None
        positions.append((event.position.string, event.position.fret))
    return tuple(positions)


def _beats_for_run(first: Beat, sixteenth_count: int) -> list[Beat]:
    result: list[Beat] = []
    remaining = sixteenth_count
    first_chunk = True
    for chunk, duration in _duration_chunks(sixteenth_count):
        events = first.events if first_chunk else _tied_events(first.events)
        result.append(replace(first, duration=duration, events=events))
        remaining -= chunk
        first_chunk = False
    if remaining != 0:
        _fatal("UNSUPPORTED_DURATION_RUN", "Could not represent a TabIt duration run.", DiagnosticArea.TIMING)
    return result


def _duration_chunks(sixteenth_count: int) -> Iterable[tuple[int, str]]:
    durations = (
        (16, "whole"),
        (12, "dotted-half"),
        (8, "half"),
        (6, "dotted-quarter"),
        (4, "quarter"),
        (3, "dotted-eighth"),
        (2, "eighth"),
        (1, "sixteenth"),
    )
    remaining = sixteenth_count
    while remaining > 0:
        for size, duration in durations:
            if size <= remaining:
                yield size, duration
                remaining -= size
                break


def _tied_events(events: tuple[Any, ...]) -> tuple[Any, ...]:
    return tuple(replace(event, tied=True) if isinstance(event, FrettedNote) else event for event in events)


def _tempo_changes(data: dict[str, Any], diagnostics: list[Diagnostic]) -> list[TempoChange]:
    header = data["header"]
    tempo = int(header.get("tempo2") or header.get("tempo1") or 120)
    seen: dict[int, int] = {}
    for body_track in data["body"]["tracks"]:
        for entry in body_track.get("notes", []):
            values = entry["values"]
            effect = values[16]
            if effect in (ord("T"), ord("t")):
                bpm = values[19] + (250 if effect == ord("t") else 0)
                space = entry["space"]
                _record_tempo_change(seen, space, bpm)
            elif effect == ord("I"):
                continue
            elif effect:
                diagnostics.append(
                    unsupported_detail_warning(
                        "UNSUPPORTED_TRACK_EFFECT",
                        f"TabIt track effect {chr(effect)!r} is not preserved in GP output yet.",
                        location=f"space {entry['space']}",
                    )
                )
        for entry in body_track.get("trackEffectChanges", []):
            for effect in entry.get("effects", []):
                if effect["effect"] == TRACK_EFFECT_TEMPO:
                    _record_tempo_change(seen, entry["space"], effect["value"])
                else:
                    _fatal("UNSUPPORTED_TRACK_EFFECT", "TabIt track effect changes are not mapped yet.", DiagnosticArea.TIMING)
    if 0 in seen:
        tempo = seen[0]
    return [TempoChange(tempo)]


def _record_tempo_change(seen: dict[int, int], space: int, bpm: int) -> None:
    if seen.get(space) == bpm:
        return
    if space in seen:
        _fatal("CONFLICTING_TEMPO_CHANGE", f"Conflicting TabIt tempo changes at space {space}.", DiagnosticArea.TEMPO)
    seen[space] = bpm
    if space != 0:
        _fatal("UNSUPPORTED_TEMPO_CHANGE", "Mid-song TabIt tempo changes are not mapped yet.", DiagnosticArea.TEMPO)


def _measure_boundaries(bar_lines: list[dict[str, Any]], space_count: int) -> tuple[int, ...]:
    boundaries = {0, space_count}
    for entry in bar_lines:
        space = int(entry["space"])
        value = int(entry["values"][0])
        change = value & 0b00001111
        if change in (1, 2, 4):  # single, close repeat, double; pre-0x70 bars are after the space.
            boundaries.add(min(space + 1, space_count))
        elif change == 3:  # open repeat; pre-0x70 bars are before the space.
            boundaries.add(space)
        elif change != 0:
            _fatal("UNKNOWN_BAR_LINE", f"Unknown TabIt bar line value {value}.", DiagnosticArea.TIMING)
    return tuple(sorted(boundary for boundary in boundaries if 0 <= boundary <= space_count))


def _measure_repeats(bar_lines: list[dict[str, Any]], boundaries: tuple[int, ...], space_count: int) -> dict[int, dict[str, Any]]:
    starts = {start: index for index, (start, _end) in enumerate(_spans(boundaries))}
    ends = {end: index for index, (_start, end) in enumerate(_spans(boundaries))}
    repeats: dict[int, dict[str, Any]] = {}
    for entry in bar_lines:
        space = int(entry["space"])
        value = int(entry["values"][0])
        change = value & 0b00001111
        endings_mask = value >> 4
        if endings_mask:
            if change != 2:
                _fatal("UNKNOWN_REPEAT_ENDING", f"TabIt repeat ending value {value} is not attached to a repeat end.", DiagnosticArea.TIMING)
            endings = tuple(index + 1 for index in range(8) if endings_mask & (1 << index))
            if not endings:
                _fatal("UNKNOWN_REPEAT_ENDING", f"Unknown TabIt repeat ending value {value}.", DiagnosticArea.TIMING)
        else:
            endings = ()

        if change == 3:
            measure_index = starts.get(space)
            if measure_index is None:
                _fatal("AMBIGUOUS_REPEAT_START", f"TabIt repeat start at space {space} is not on a measure boundary.", DiagnosticArea.TIMING)
            repeats.setdefault(measure_index, {})["start"] = True
        elif change == 2:
            measure_index = ends.get(min(space + 1, space_count))
            if measure_index is None:
                _fatal("AMBIGUOUS_REPEAT_END", f"TabIt repeat end at space {space} is not on a measure boundary.", DiagnosticArea.TIMING)
            repeats.setdefault(measure_index, {})["end"] = True
        elif change not in (0, 1, 4):
            _fatal("UNKNOWN_BAR_LINE", f"Unknown TabIt bar line value {value}.", DiagnosticArea.TIMING)

        if endings:
            measure_index = ends.get(min(space + 1, space_count))
            if measure_index is None:
                _fatal("AMBIGUOUS_REPEAT_ENDING", f"TabIt repeat ending at space {space} is not on a measure boundary.", DiagnosticArea.TIMING)
            repeats.setdefault(measure_index, {})["endings"] = endings
    return repeats


def _spans(boundaries: tuple[int, ...]) -> Iterable[tuple[int, int]]:
    for start, end in zip(boundaries, boundaries[1:]):
        if end > start:
            yield start, end


def _time_signature_for_span(space_span: int) -> TimeSignature:
    if space_span % SIXTEENTH_SPACES_PER_QUARTER == 0:
        return TimeSignature(space_span // SIXTEENTH_SPACES_PER_QUARTER, 4)
    return TimeSignature(space_span, 16)


def _tuning(metadata: dict[str, Any], string_count: int) -> Tuning:
    transpose = int(metadata.get("transposeHalfSteps") or 0)
    deltas = metadata["tuningDeltas"]
    base_tuning = OPEN_STRING_TO_MIDI_NOTE_LOW_TO_HIGH[string_count]
    low_to_high = tuple(
        base_tuning[string] + _tuning_delta(deltas[string]) + transpose for string in range(string_count)
    )
    return Tuning(tuple(reversed(low_to_high)))


def _midi_note(metadata: dict[str, Any], string: int, value: int) -> int:
    transpose = int(metadata.get("transposeHalfSteps") or 0)
    base_tuning = OPEN_STRING_TO_MIDI_NOTE_LOW_TO_HIGH[_required_int(metadata, "stringCount")]
    return base_tuning[string] + _tuning_delta(metadata["tuningDeltas"][string]) + transpose + value


def _tuning_delta(value: int) -> int:
    return int(value)


def _channel(metadata: dict[str, Any]) -> int | None:
    channel = metadata.get("midiChannel")
    if channel is None or int(channel) < 0:
        return None
    return int(channel) + 1


def _instrument(metadata: dict[str, Any]) -> int:
    return _required_int(metadata, "cleanGuitar") & 0b01111111


def _instrument_change(values: list[int]) -> int | None:
    if values[16] == ord("I"):
        return values[19] & 0b01111111
    return None


def _reject_unsupported_effects(entries: list[dict[str, Any]], *, index: int, string_count: int) -> None:
    for entry in entries:
        note_values = entry["values"]
        for string in range(string_count):
            effect = note_values[8 + string]
            if effect and effect not in SUPPORTED_STRING_EFFECT_VALUES:
                _fatal(
                    "UNSUPPORTED_STRING_EFFECT",
                    f"Unsupported TabIt string effect {chr(effect)!r} at track {index + 1}, space {entry['space']}, string {string + 1} may change required musical content.",
                    DiagnosticArea.NOTES,
                )


def _effect_for_string(values: list[int], string: int) -> str | None:
    return STRING_EFFECTS.get(values[8 + string])


def _beat_string_effects(values: list[int], started: list[bool], string_count: int) -> tuple[str, ...]:
    effects: list[str] = []
    for string in range(string_count):
        effect_value = values[8 + string]
        if effect_value == ord("p") and started[string]:
            continue
        effect = BEAT_STRING_EFFECTS.get(effect_value)
        if effect and effect not in effects:
            effects.append(effect)
    return tuple(effects)


def _required_int(data: dict[str, Any], key: str) -> int:
    value = data.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        _fatal("INVALID_TABIT_JSON", f"Missing or invalid integer field {key!r}.", DiagnosticArea.TRACKS)
    return value


def _fatal(code: str, message: str, area: DiagnosticArea) -> None:
    raise FatalConversionError(fatal_ambiguity(code, message, area=area))


__all__ = ["song_from_tabit_json"]
