from __future__ import annotations

from pathlib import Path
import zlib

import pytest

from tabit_to_gp.errors import FatalConversionError
from tabit_to_gp.tbt.parser import parse_low_level_tbt, parse_tbt
from tabit_to_gp.tbt.model import FrettedNote, PercussionNote, TrackKind
from tabit_to_gp.tbt.semantic import song_from_tabit_json


ROOT = Path(__file__).resolve().parents[1]
ROOT_TBT_FILES = tuple(sorted(ROOT.glob("*.tbt")))


def _local_sample(name: str) -> Path:
    path = ROOT / name
    if not path.is_file():
        pytest.skip(f"local sample {name} is not available")
    return path


def test_parse_low_level_tbt_reads_known_vile_sections() -> None:
    vile = _local_sample("vile.tbt")
    parsed = parse_low_level_tbt(vile)

    assert parsed.path == vile
    assert len(parsed.data) == 1992
    assert parsed.version == "1.6"
    assert [(section.offset, section.compressed_size, len(section.decompressed)) for section in parsed.zlib_sections] == [
        (64, 84, 148),
        (148, 1844, 16696),
    ]


def test_parse_tbt_returns_song_for_vile() -> None:
    vile = _local_sample("vile.tbt")
    document = parse_tbt(vile)

    assert document.source_path == vile
    assert document.song is not None
    assert len(document.song.tracks) == 6
    assert document.song.tracks[0].kind is TrackKind.FRETTED
    assert document.song.tracks[2].kind is TrackKind.PERCUSSION
    assert document.song.tracks[0].tuning is not None
    assert document.song.tracks[0].tuning.pitches[0] == 64
    assert document.song.tracks[2].tuning is None
    assert document.song.tempo_changes[0].bpm == 80
    assert len(document.song.tracks[0].measures) == 181
    assert document.song.tracks[0].measures[0].time_signature is not None
    assert document.song.tracks[0].measures[0].time_signature.numerator == 4
    assert document.song.tracks[0].measures[0].time_signature.denominator == 4
    assert document.song.tracks[0].instrument == 29
    assert document.warnings == ()


def test_parse_tbt_maps_fretted_and_percussion_events() -> None:
    song = parse_tbt(_local_sample("vile.tbt")).song
    assert song is not None

    fretted_event = next(
        event
        for measure in song.tracks[0].measures
        for beat in measure.beats
        for event in beat.events
        if isinstance(event, FrettedNote)
    )
    percussion_event = next(
        event
        for measure in song.tracks[2].measures
        for beat in measure.beats
        for event in beat.events
        if isinstance(event, PercussionNote)
    )

    assert fretted_event.position.string > 0
    assert fretted_event.position.fret >= 0
    assert percussion_event.midi_note is not None
    assert percussion_event.midi_note >= 35


def test_parse_tbt_maps_supported_string_effects() -> None:
    mire = parse_tbt(_local_sample("mire.tbt")).song
    unending = parse_tbt(_local_sample("unending.tbt")).song
    assert mire is not None
    assert unending is not None

    soft_note = next(
        event
        for track in mire.tracks
        for measure in track.measures
        for beat in measure.beats
        for event in beat.events
        if isinstance(event, FrettedNote) and "soft" in event.effects
    )
    slide_note = next(
        event
        for track in unending.tracks
        for measure in track.measures
        for beat in measure.beats
        for event in beat.events
        if isinstance(event, FrettedNote) and "slide_into_from_below" in event.effects
    )

    assert soft_note.velocity == 64
    assert slide_note.effects == ("slide_into_from_below",)


def test_parse_tbt_coalesces_sustained_notes_to_real_durations() -> None:
    song = parse_tbt(_local_sample("mire.tbt")).song
    assert song is not None

    durations = {
        beat.duration
        for track in song.tracks
        if track.kind is TrackKind.FRETTED
        for measure in track.measures
        for beat in measure.beats
    }

    assert "half" in durations
    assert "dotted-half" in durations
    assert "quarter" in durations


@pytest.mark.parametrize("sample", ROOT_TBT_FILES, ids=lambda path: path.name)
def test_parse_low_level_tbt_reads_all_root_samples(sample: Path) -> None:
    parsed = parse_low_level_tbt(sample)

    assert parsed.path == sample
    assert parsed.version == "1.6"
    assert parsed.header.version_number == 0x6F
    assert parsed.header.track_count == len(parsed.metadata.tracks)
    assert parsed.header.tempo > 0
    assert len(parsed.zlib_sections) == 2
    assert parsed.zlib_sections[0].offset == 64
    assert parsed.zlib_sections[1].offset == 64 + parsed.zlib_sections[0].compressed_size
    assert all(track.string_count > 0 for track in parsed.metadata.tracks)


@pytest.mark.parametrize("sample", ROOT_TBT_FILES, ids=lambda path: path.name)
def test_parse_tbt_returns_song_for_all_root_samples(sample: Path) -> None:
    document = parse_tbt(sample)

    assert document.source_path == sample
    assert document.song is not None
    assert document.song.tracks
    assert document.song.tempo_changes
    assert all(track.measures for track in document.song.tracks)
    assert document.warnings == ()


def test_song_from_tabit_json_rejects_unknown_string_effect() -> None:
    data = _minimal_song_json(space_count=1)
    data["body"]["tracks"][0]["notes"][0]["values"][8] = ord("~")

    with pytest.raises(FatalConversionError, match="Unsupported TabIt string effect '~' at track 1, space 0, string 1"):
        song_from_tabit_json(data)


def test_song_from_tabit_json_maps_pull_off_on_started_note() -> None:
    data = _minimal_song_json(space_count=1)
    data["body"]["tracks"][0]["notes"][0]["values"][0] = 0x80 + 5
    data["body"]["tracks"][0]["notes"][0]["values"][8] = ord("p")

    song = song_from_tabit_json(data)
    event = song.tracks[0].measures[0].beats[0].events[0]

    assert isinstance(event, FrettedNote)
    assert event.effects == ("pull_off",)


def test_song_from_tabit_json_preserves_orphaned_string_effect_markers() -> None:
    data = _minimal_song_json(space_count=1)
    data["body"]["tracks"][0]["notes"][0]["values"][8] = ord("p")
    data["body"]["tracks"][0]["notes"][0]["values"][9] = ord("w")

    song = song_from_tabit_json(data)
    beat = song.tracks[0].measures[0].beats[0]

    assert beat.string_effects == ("pull_off_marker", "whammy_bar")


def test_song_from_tabit_json_maps_seven_string_tbt_base_tuning() -> None:
    data = _minimal_song_json(space_count=1)
    data["metadata"]["tracks"][0]["stringCount"] = 7

    song = song_from_tabit_json(data)

    assert song.tracks[0].tuning is not None
    assert song.tracks[0].tuning.pitches == (0, 64, 59, 55, 50, 45, 40)


def test_song_from_tabit_json_maps_eight_string_tbt_base_tuning() -> None:
    data = _minimal_song_json(space_count=1)
    data["metadata"]["tracks"][0]["stringCount"] = 8

    song = song_from_tabit_json(data)

    assert song.tracks[0].tuning is not None
    assert song.tracks[0].tuning.pitches == (0, 0, 64, 59, 55, 50, 45, 40)


def test_song_from_tabit_json_keeps_signed_adapter_tuning_delta() -> None:
    data = _minimal_song_json(space_count=1)
    data["metadata"]["tracks"][0]["stringCount"] = 7
    data["metadata"]["tracks"][0]["tuningDeltas"][6] = 64

    song = song_from_tabit_json(data)

    assert song.tracks[0].tuning is not None
    assert song.tracks[0].tuning.pitches == (64, 64, 59, 55, 50, 45, 40)


def test_parse_tbt_maps_promised_track_3_as_drop_a_bass() -> None:
    song = parse_tbt(_local_sample("promised.tbt")).song
    assert song is not None

    track = song.tracks[2]

    assert track.tuning is not None
    assert track.tuning.pitches == (38, 33, 28, 21)


def test_song_from_tabit_json_maps_repeat_start_end_and_ending() -> None:
    data = _minimal_song_json(space_count=32)
    data["body"]["barLines"] = [
        {"space": 0, "values": [3]},
        {"space": 15, "values": [1]},
        {"space": 31, "values": [0x12]},
    ]

    song = song_from_tabit_json(data)
    measures = song.tracks[0].measures

    assert measures[0].repeat_start
    assert not measures[0].repeat_end
    assert measures[1].repeat_end
    assert measures[1].repeat_endings == (1,)


def test_song_from_tabit_json_accepts_initial_tempo_effect() -> None:
    data = _minimal_song_json(space_count=1)
    data["body"]["tracks"][0]["notes"][0]["values"][16] = ord("T")
    data["body"]["tracks"][0]["notes"][0]["values"][19] = 144

    song = song_from_tabit_json(data)

    assert song.tempo_changes[0].bpm == 144


def test_song_from_tabit_json_rejects_later_tempo_change() -> None:
    data = _minimal_song_json(space_count=2)
    data["body"]["tracks"][0]["notes"].append({"space": 1, "values": [0] * 20})
    data["body"]["tracks"][0]["notes"][1]["values"][16] = ord("T")
    data["body"]["tracks"][0]["notes"][1]["values"][19] = 144

    with pytest.raises(FatalConversionError, match="UNSUPPORTED_TEMPO_CHANGE"):
        song_from_tabit_json(data)


def test_song_from_tabit_json_rejects_later_track_effect_tempo_change() -> None:
    data = _minimal_song_json(space_count=2)
    data["body"]["tracks"][0]["trackEffectChanges"] = [
        {"space": 1, "effects": [{"effect": 3, "value": 144}]}
    ]

    with pytest.raises(FatalConversionError, match="UNSUPPORTED_TEMPO_CHANGE"):
        song_from_tabit_json(data)


def test_song_from_tabit_json_rejects_repeat_ending_without_repeat_end() -> None:
    data = _minimal_song_json(space_count=16)
    data["body"]["barLines"] = [{"space": 15, "values": [0x11]}]

    with pytest.raises(FatalConversionError, match="UNKNOWN_REPEAT_ENDING"):
        song_from_tabit_json(data)


def test_song_from_tabit_json_rejects_conflicting_tempo_changes() -> None:
    data = _minimal_song_json(space_count=1, track_count=2)
    for bpm, track in zip((120, 144), data["body"]["tracks"], strict=True):
        track["notes"][0]["values"][16] = ord("T")
        track["notes"][0]["values"][19] = bpm

    with pytest.raises(FatalConversionError, match="CONFLICTING_TEMPO_CHANGE"):
        song_from_tabit_json(data)


def test_parse_low_level_tbt_rejects_invalid_magic(tmp_path: Path) -> None:
    bad = tmp_path / "bad.tbt"
    bad.write_bytes(b"not a tabit file")

    with pytest.raises(FatalConversionError, match="INVALID_TBT_HEADER"):
        parse_low_level_tbt(bad)


def test_parse_low_level_tbt_accepts_variable_header_and_stream_offsets(
    tmp_path: Path,
) -> None:
    metadata = bytes(
        [
            6,  # string count
            27, 0, 96,  # clean guitar, muted guitar, volume
            0, 0,  # transpose, MIDI bank
            0, 0,  # reverb, chorus
            64, 24,  # pan, highest note
            0, 0,  # display MIDI note numbers, MIDI channel
            0, 0,  # top and bottom line text flags
            0, 0, 0, 0, 0, 0, 0, 0,  # tuning deltas
            0,  # drum flag
        ]
    ) + b"\x00\x00" * 5
    first = zlib.compress(metadata)
    second = zlib.compress(b"score" * 100)
    header = bytearray(b"TBT\x6f\x8c\x01\x031.6".ljust(64, b"\x00"))
    header[0x2E:0x30] = (140).to_bytes(2, "little")
    header[0x30:0x34] = len(first).to_bytes(4, "little")
    header[0x38:0x3C] = (64 + len(first) + len(second)).to_bytes(4, "little")
    sample = tmp_path / "variant.tbt"
    sample.write_bytes(bytes(header) + first + second)

    parsed = parse_low_level_tbt(sample)

    assert parsed.version == "1.6"
    assert parsed.header.track_count == 1
    assert parsed.header.tempo == 140
    assert parsed.metadata.tracks[0].string_count == 6
    assert [(section.offset, len(section.decompressed)) for section in parsed.zlib_sections] == [
        (64, len(metadata)),
        (64 + len(first), 500),
    ]


def _minimal_song_json(*, space_count: int, track_count: int = 1) -> dict:
    metadata_track = {
        "stringCount": 6,
        "cleanGuitar": 29,
        "mutedGuitar": 0,
        "volume": 96,
        "topLineText": 0,
        "bottomLineText": 0,
        "tuningDeltas": [0, 0, 0, 0, 0, 0, 0, 0],
        "drums": 0,
    }
    body_track = {"notes": [{"space": 0, "values": [0] * 20}]}
    return {
        "schemaVersion": 1,
        "versionNumber": 0x6F,
        "header": {
            "versionNumber": 0x6F,
            "tempo1": 120,
            "trackCount": track_count,
            "featureBitfield": 0,
            "spaceCount": space_count,
        },
        "metadata": {"tracks": [metadata_track.copy() for _ in range(track_count)]},
        "body": {
            "barLines": [],
            "tracks": [{"notes": [{"space": note["space"], "values": list(note["values"])} for note in body_track["notes"]]} for _ in range(track_count)],
        },
    }
