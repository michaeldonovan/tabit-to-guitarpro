"""Guitar Pro writer for the neutral internal model."""

from __future__ import annotations

from pathlib import Path

import guitarpro
from guitarpro import models as gp

from tabit_to_gp.diagnostics import DiagnosticArea, fatal_ambiguity
from tabit_to_gp.errors import FatalConversionError
from tabit_to_gp.gp.mapping import duration_value, is_dotted_duration
from tabit_to_gp.tbt.model import (
    BeatKind,
    FrettedNote,
    PercussionNote,
    Song,
    TimeSignature,
    Track,
)


GP5_VERSION = (5, 1, 0)
DEFAULT_TIME_SIGNATURE = TimeSignature(4, 4)
DEFAULT_TUNING = (64, 59, 55, 50, 45, 40)
GP_PERCUSSION_STRING_COUNT = 7


def write_gp(song: Song, output_path: str | Path) -> Path:
    """Write a neutral song model to a GP5 file and return the output path."""

    path = Path(output_path)
    gp_song = build_gp_song(song)
    with path.open("wb") as stream:
        guitarpro.write(gp_song, stream, version=GP5_VERSION)
    return path


def build_gp_song(song: Song) -> gp.Song:
    """Build a PyGuitarPro song from the neutral model."""

    if not song.tracks:
        _fatal("NO_TRACKS", "Cannot write a Guitar Pro file without tracks.", DiagnosticArea.TRACKS)
    _reject_later_tempo_changes(song)

    headers = _build_measure_headers(song)
    gp_song = gp.Song(
        versionTuple=GP5_VERSION,
        title=song.metadata.title or "",
        artist=song.metadata.artist or "",
        album=song.metadata.album or "",
        music=song.metadata.composer or "",
        tab=song.metadata.transcriber or "",
        copyright=song.metadata.copyright or "",
        instructions=song.metadata.comments or "",
        tempo=_initial_tempo(song),
        measureHeaders=headers,
        tracks=[],
    )

    for index, track in enumerate(song.tracks, start=1):
        gp_song.tracks.append(_build_track(gp_song, track, index, headers))

    return gp_song


def _build_measure_headers(song: Song) -> list[gp.MeasureHeader]:
    measure_count = max(len(track.measures) for track in song.tracks)
    if measure_count == 0:
        _fatal("NO_MEASURES", "Cannot write tracks without measures.", DiagnosticArea.TIMING)

    headers: list[gp.MeasureHeader] = []
    start = 960
    for index in range(measure_count):
        signature = _time_signature_for_measure(song, index)
        header = gp.MeasureHeader(
            number=index + 1,
            start=start,
            timeSignature=gp.TimeSignature(
                signature.numerator,
                gp.Duration(signature.denominator),
            ),
        )
        _apply_repeats(header, song, index)
        headers.append(header)
        start = header.end
    return headers


def _time_signature_for_measure(song: Song, measure_index: int) -> TimeSignature:
    for track in song.tracks:
        if measure_index < len(track.measures):
            signature = track.measures[measure_index].time_signature
            if signature is not None:
                return signature
    if song.time_signatures:
        return song.time_signatures[min(measure_index, len(song.time_signatures) - 1)]
    return DEFAULT_TIME_SIGNATURE


def _build_track(
    gp_song: gp.Song,
    track: Track,
    number: int,
    headers: list[gp.MeasureHeader],
) -> gp.Track:
    strings = _strings_for_track(track)
    midi_channel = gp.MidiChannel(channel=(track.channel - 1) if track.channel else number - 1)
    if track.instrument is not None:
        midi_channel.instrument = track.instrument
    if track.is_percussion:
        midi_channel.channel = 9
        midi_channel.instrument = 0

    gp_track = gp.Track(
        gp_song,
        number=number,
        name=track.name,
        isPercussionTrack=track.is_percussion,
        strings=strings,
        channel=midi_channel,
        measures=[],
    )

    for index, header in enumerate(headers):
        gp_measure = gp.Measure(gp_track, header)
        if index < len(track.measures):
            gp_measure.voices[0].beats.extend(
                _build_beats(gp_measure.voices[0], track.measures[index].beats, track)
            )
        gp_track.measures.append(gp_measure)
    return gp_track


def _strings_for_track(track: Track) -> list[gp.GuitarString]:
    if track.is_percussion:
        return [gp.GuitarString(number, 60) for number in range(1, GP_PERCUSSION_STRING_COUNT + 1)]

    pitches = track.tuning.pitches if track.tuning is not None else DEFAULT_TUNING
    return [gp.GuitarString(number, pitch) for number, pitch in enumerate(pitches, start=1)]


def _build_beats(voice: gp.Voice, beats: tuple, track: Track) -> list[gp.Beat]:
    return [_build_beat(voice, beat, track) for beat in beats]


def _build_beat(voice: gp.Voice, beat, track: Track) -> gp.Beat:
    status = gp.BeatStatus.rest if beat.kind is BeatKind.REST else gp.BeatStatus.normal
    gp_beat = gp.Beat(
        voice,
        duration=gp.Duration(duration_value(beat.duration), isDotted=is_dotted_duration(beat.duration)),
        status=status,
    )
    if beat.instrument is not None:
        gp_beat.effect.mixTableChange = gp.MixTableChange(instrument=gp.MixTableItem(beat.instrument))
    _apply_string_effects(gp_beat, beat.string_effects)

    percussion_string = 1
    for event in beat.events:
        if isinstance(event, FrettedNote):
            if track.is_percussion:
                _fatal(
                    "FRETTED_NOTE_ON_PERCUSSION_TRACK",
                    "Fretted note found on percussion track; refusing to guess mapping.",
                    DiagnosticArea.NOTES,
                )
            if event.position.string > len(track.tuning.pitches if track.tuning else DEFAULT_TUNING):
                _fatal(
                    "STRING_OUT_OF_RANGE",
                    f"String {event.position.string} is outside the track tuning.",
                    DiagnosticArea.NOTES,
                )
            gp_beat.notes.append(_build_fretted_gp_note(gp_beat, event))
        elif isinstance(event, PercussionNote):
            if not track.is_percussion or event.midi_note is None:
                _fatal(
                    "AMBIGUOUS_PERCUSSION_NOTE",
                    "Percussion events require a percussion track and explicit MIDI note.",
                    DiagnosticArea.PERCUSSION,
                )
            if percussion_string > GP_PERCUSSION_STRING_COUNT:
                _fatal(
                    "TOO_MANY_SIMULTANEOUS_PERCUSSION_NOTES",
                    "A Guitar Pro percussion beat cannot contain more than seven simultaneous drum notes.",
                    DiagnosticArea.PERCUSSION,
                )
            gp_beat.notes.append(
                gp.Note(
                    gp_beat,
                    value=event.midi_note,
                    velocity=event.velocity or 95,
                    string=percussion_string,
                    type=gp.NoteType.normal,
                )
            )
            percussion_string += 1
        else:
            _fatal("UNKNOWN_NOTE_EVENT", "Unknown note event type.", DiagnosticArea.NOTES)

    if not gp_beat.notes and status is gp.BeatStatus.normal:
        gp_beat.status = gp.BeatStatus.rest
    return gp_beat


def _initial_tempo(song: Song) -> int:
    return song.tempo_changes[0].bpm if song.tempo_changes else 120


def _reject_later_tempo_changes(song: Song) -> None:
    if song.tempo_changes and (song.tempo_changes[0].measure_index != 0 or song.tempo_changes[0].beat_index != 0):
        _fatal("UNSUPPORTED_TEMPO_CHANGE", "GP5 writer cannot silently move a later tempo change to the song start.", DiagnosticArea.TEMPO)
    for change in song.tempo_changes[1:]:
        if change.measure_index != 0 or change.beat_index != 0:
            _fatal("UNSUPPORTED_TEMPO_CHANGE", "GP5 writer cannot silently drop mid-song tempo changes.", DiagnosticArea.TEMPO)
    if len(song.tempo_changes) > 1:
        _fatal("UNSUPPORTED_TEMPO_CHANGE", "GP5 writer cannot silently drop multiple tempo changes.", DiagnosticArea.TEMPO)


def _apply_repeats(header: gp.MeasureHeader, song: Song, measure_index: int) -> None:
    measures = [track.measures[measure_index] for track in song.tracks if measure_index < len(track.measures)]
    if not measures:
        return
    repeat_start = any(measure.repeat_start for measure in measures)
    repeat_end = any(measure.repeat_end for measure in measures)
    repeat_count = measures[0].repeat_count
    endings = tuple(sorted({ending for measure in measures for ending in measure.repeat_endings}))
    if any(
        measure.repeat_start != repeat_start
        or measure.repeat_end != repeat_end
        or measure.repeat_count != repeat_count
        or tuple(sorted(measure.repeat_endings)) != endings
        for measure in measures
    ):
        _fatal("CONFLICTING_REPEATS", "Tracks disagree on measure repeat metadata.", DiagnosticArea.TIMING)
    header.isRepeatOpen = repeat_start
    if repeat_end:
        header.repeatClose = repeat_count
    if endings:
        header.repeatAlternative = sum(1 << (ending - 1) for ending in endings)


def _build_fretted_gp_note(beat: gp.Beat, event: FrettedNote) -> gp.Note:
    note = gp.Note(
        beat,
        value=event.position.fret,
        velocity=event.velocity or 95,
        string=event.position.string,
        type=gp.NoteType.tie if event.tied else gp.NoteType.normal,
    )
    if "slide_into_from_below" in event.effects:
        note.effect.slides.append(gp.SlideType.intoFromBelow)
    if "pull_off" in event.effects:
        note.effect.hammer = True
    return note


def _apply_string_effects(beat: gp.Beat, effects: tuple[str, ...]) -> None:
    labels: list[str] = []
    if "pull_off_marker" in effects:
        labels.append("p")
    if "whammy_bar" in effects:
        labels.append("w")
        beat.effect.tremoloBar = gp.BendEffect(
            type=gp.BendType.dip,
            value=100,
            points=[
                gp.BendPoint(position=0, value=0),
                gp.BendPoint(position=6, value=-100),
                gp.BendPoint(position=12, value=0),
            ],
        )
    if labels:
        beat.text = " ".join(labels)


def _fatal(code: str, message: str, area: DiagnosticArea) -> None:
    raise FatalConversionError(fatal_ambiguity(code, message, area=area))


__all__ = ["GP5_VERSION", "build_gp_song", "write_gp"]
