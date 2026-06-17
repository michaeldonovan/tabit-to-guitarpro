"""Low-level Tabit parser spike.

This module intentionally stops at validated container-level reading. It does
not infer notes or timing until the binary structures are understood well enough
to avoid guessing required musical content.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
import zlib

from tabit_to_gp.diagnostics import (
    DiagnosticArea,
    fatal_ambiguity,
)
from tabit_to_gp.errors import FatalConversionError

from .cpp_adapter import load_tabit_json
from .model import TbtDocument
from .semantic import song_from_tabit_json


TBT_MAGIC = b"TBT"
FIRST_ZLIB_OFFSET = 64
STANDARD_TUNING = (64, 59, 55, 50, 45, 40, 35, 30)


@dataclass(frozen=True, slots=True)
class TbtHeader:
    """Decoded 64-byte Tabit file header."""

    version_number: int
    version_string: str | None
    track_count: int
    feature_bitfield: int
    bar_count: int
    space_count: int
    last_non_empty_space: int
    tempo: int
    compressed_metadata_len: int
    crc32_body: int
    total_byte_count: int
    crc32_header: int


@dataclass(frozen=True, slots=True)
class TbtTrackMetadata:
    """Per-track metadata decoded from the metadata stream."""

    string_count: int
    tuning_deltas: tuple[int, ...]
    drum: bool
    midi_channel: int
    volume: int
    pan: int


@dataclass(frozen=True, slots=True)
class TbtMetadata:
    """Decoded Tabit metadata stream."""

    tracks: tuple[TbtTrackMetadata, ...]
    title: str
    artist: str
    album: str
    transcribed_by: str
    comment: str


@dataclass(frozen=True, slots=True)
class ZlibSection:
    """A complete zlib stream found at a known Tabit container offset."""

    offset: int
    compressed_size: int
    decompressed: bytes


@dataclass(frozen=True, slots=True)
class LowLevelTbtFile:
    """Lossless low-level facts decoded from a Tabit file."""

    path: Path
    data: bytes
    header: TbtHeader
    metadata: TbtMetadata
    zlib_sections: tuple[ZlibSection, ...]

    @property
    def version(self) -> str | None:
        """Return the human-readable Tabit version string."""

        return self.header.version_string


def parse_tbt(path: str | Path) -> TbtDocument:
    """Parse TabIt data into a neutral song model."""

    source_path = Path(path)
    song = song_from_tabit_json(load_tabit_json(source_path))
    return TbtDocument(source_path=source_path, song=song, diagnostics=tuple(song.diagnostics))


def parse_low_level_tbt(path: str | Path) -> LowLevelTbtFile:
    """Read magic/version and known zlib streams from a Tabit file."""

    source_path = Path(path)
    data = source_path.read_bytes()
    if not data.startswith(TBT_MAGIC):
        _fatal(
            "INVALID_TBT_HEADER",
            f"{source_path} does not start with the expected Tabit magic header.",
            DiagnosticArea.TRACKS,
        )

    header = _read_header(data)
    sections = _read_zlib_sections(data)
    return LowLevelTbtFile(
        path=source_path,
        data=data,
        header=header,
        metadata=_read_metadata(sections[0].decompressed, header),
        zlib_sections=sections,
    )


def _read_header(data: bytes) -> TbtHeader:
    if len(data) < FIRST_ZLIB_OFFSET:
        _fatal("TRUNCATED_TBT_HEADER", "Tabit header is shorter than 64 bytes.", DiagnosticArea.TRACKS)

    return TbtHeader(
        version_number=data[3],
        version_string=_read_version(data),
        track_count=data[5],
        feature_bitfield=data[0x0B],
        bar_count=struct.unpack_from("<H", data, 0x28)[0],
        space_count=struct.unpack_from("<H", data, 0x2A)[0],
        last_non_empty_space=struct.unpack_from("<H", data, 0x2C)[0],
        tempo=struct.unpack_from("<H", data, 0x2E)[0],
        compressed_metadata_len=struct.unpack_from("<I", data, 0x30)[0],
        crc32_body=struct.unpack_from("<I", data, 0x34)[0],
        total_byte_count=struct.unpack_from("<I", data, 0x38)[0],
        crc32_header=struct.unpack_from("<I", data, 0x3C)[0],
    )


def _read_metadata(data: bytes, header: TbtHeader) -> TbtMetadata:
    reader = _ByteReader(data)
    track_count = header.track_count

    if header.version_number >= 0x70:
        reader.read(4 * track_count)

    string_counts = tuple(reader.read(track_count))
    reader.read(track_count)  # clean guitar block
    reader.read(track_count)  # muted guitar block
    volumes = tuple(reader.read(track_count))

    if header.version_number >= 0x71:
        reader.read(track_count)  # modulation block
        reader.read(2 * track_count)  # pitch bend block

    reader.read(track_count)  # transpose half steps block
    reader.read(track_count)  # MIDI bank block
    reader.read(track_count)  # reverb block
    reader.read(track_count)  # chorus block
    pans = tuple(reader.read(track_count))
    reader.read(track_count)  # highest note block
    reader.read(track_count)  # display MIDI note numbers block
    midi_channels = tuple(reader.read(track_count))
    reader.read(track_count)  # top line text block
    reader.read(track_count)  # bottom line text block

    tuning_deltas: list[tuple[int, ...]] = []
    for _ in range(track_count):
        tuning_deltas.append(tuple(_signed_byte(value) for value in reader.read(8)))

    drum_flags = tuple(reader.read(track_count))
    title = reader.read_pascal2()
    artist = reader.read_pascal2()
    album = reader.read_pascal2()
    transcribed_by = reader.read_pascal2()
    comment = reader.read_pascal2()

    tracks = tuple(
        TbtTrackMetadata(
            string_count=string_counts[index],
            tuning_deltas=tuning_deltas[index],
            drum=bool(drum_flags[index]),
            midi_channel=midi_channels[index],
            volume=volumes[index],
            pan=pans[index],
        )
        for index in range(track_count)
    )
    return TbtMetadata(
        tracks=tracks,
        title=title,
        artist=artist,
        album=album,
        transcribed_by=transcribed_by,
        comment=comment,
    )


def _read_zlib_section(data: bytes, offset: int) -> ZlibSection:
    if offset >= len(data):
        _fatal(
            "MISSING_TBT_ZLIB_SECTION",
            f"Expected Tabit zlib section at offset {offset}, but the file is too short.",
            DiagnosticArea.TIMING,
        )

    decompressor = zlib.decompressobj()
    try:
        decompressed = decompressor.decompress(data[offset:])
    except zlib.error as exc:
        _fatal(
            "INVALID_TBT_ZLIB_SECTION",
            f"Could not decompress Tabit zlib section at offset {offset}: {exc}.",
            DiagnosticArea.TIMING,
        )

    if not decompressor.eof:
        _fatal(
            "TRUNCATED_TBT_ZLIB_SECTION",
            f"Tabit zlib section at offset {offset} did not terminate cleanly.",
            DiagnosticArea.TIMING,
        )

    compressed_size = len(data[offset:]) - len(decompressor.unused_data)
    return ZlibSection(
        offset=offset,
        compressed_size=compressed_size,
        decompressed=decompressed,
    )


def _read_zlib_sections(data: bytes) -> tuple[ZlibSection, ...]:
    sections: list[ZlibSection] = []
    offset = FIRST_ZLIB_OFFSET
    while offset < len(data):
        section = _read_zlib_section(data, offset)
        if section.compressed_size <= 0:
            _fatal(
                "EMPTY_TBT_ZLIB_SECTION",
                f"Tabit zlib section at offset {offset} is empty.",
                DiagnosticArea.TIMING,
            )
        sections.append(section)
        offset += section.compressed_size
    return tuple(sections)


def _read_version(data: bytes) -> str | None:
    window = data[len(TBT_MAGIC) : 32]
    for token in window.split(b"\x00"):
        version = "".join(
            chr(byte) for byte in token if 48 <= byte <= 57 or byte == ord(".")
        ).strip(".")
        if version:
            return version
    return None


def _signed_byte(value: int) -> int:
    return value - 256 if value >= 128 else value


@dataclass(slots=True)
class _ByteReader:
    data: bytes
    offset: int = 0

    def read(self, size: int) -> bytes:
        end = self.offset + size
        if end > len(self.data):
            _fatal(
                "TRUNCATED_TBT_METADATA",
                "Tabit metadata ended before all declared fields could be read.",
                DiagnosticArea.TRACKS,
            )
        value = self.data[self.offset : end]
        self.offset = end
        return value

    def read_pascal2(self) -> str:
        raw_length = self.read(2)
        length = struct.unpack("<H", raw_length)[0]
        return self.read(length).decode("latin-1")


def _fatal(code: str, message: str, area: DiagnosticArea) -> None:
    raise FatalConversionError(fatal_ambiguity(code, message, area=area))


__all__ = [
    "FIRST_ZLIB_OFFSET",
    "LowLevelTbtFile",
    "STANDARD_TUNING",
    "TBT_MAGIC",
    "TbtHeader",
    "TbtMetadata",
    "TbtTrackMetadata",
    "ZlibSection",
    "parse_low_level_tbt",
    "parse_tbt",
]
