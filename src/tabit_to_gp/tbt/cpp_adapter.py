"""Python wrapper for the native ``tabit-to-json`` parser adapter."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

from tabit_to_gp.diagnostics import DiagnosticArea, fatal_ambiguity
from tabit_to_gp.errors import FatalConversionError


SCHEMA_VERSION = 1
EXECUTABLE_ENV = "tabit_TO_JSON"


def default_tabit_to_json_path() -> Path:
    """Return the bundled adapter path or the default development build path."""

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass is not None:
        return Path(meipass) / _adapter_executable_name()

    bundled_adapter = Path(__file__).resolve().parents[1] / "native" / _adapter_executable_name()
    if bundled_adapter.is_file():
        return bundled_adapter

    return Path(__file__).resolve().parents[2] / "native" / "build" / _adapter_executable_name()


def _adapter_executable_name() -> str:
    return "tabit-to-json.exe" if os.name == "nt" else "tabit-to-json"


def load_tabit_json(path: str | Path, executable: str | Path | None = None) -> dict[str, Any]:
    """Run the native adapter and return validated JSON data."""

    source_path = Path(path)
    adapter_path = Path(executable or os.environ.get(EXECUTABLE_ENV) or default_tabit_to_json_path())
    if not adapter_path.is_file():
        _fatal(
            "TABIT_JSON_ADAPTER_NOT_FOUND",
            f"Native TabIt JSON adapter was not found at {adapter_path}.",
            DiagnosticArea.TRACKS,
        )

    try:
        completed = subprocess.run(
            [str(adapter_path), str(source_path)],
            check=False,
            capture_output=True,
        )
    except OSError as exc:
        _fatal(
            "TABIT_JSON_ADAPTER_FAILED",
            f"Could not run native TabIt JSON adapter: {exc}.",
            DiagnosticArea.TRACKS,
        )

    if completed.returncode != 0:
        detail = _decode_process_output(completed.stderr).strip() or _decode_process_output(completed.stdout).strip() or "unknown adapter failure"
        _fatal(
            "TABIT_JSON_ADAPTER_FAILED",
            f"Native TabIt JSON adapter failed: {detail}.",
            DiagnosticArea.TRACKS,
        )

    try:
        stdout = completed.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        _fatal(
            "INVALID_TABIT_JSON",
            f"Native TabIt JSON adapter emitted non-UTF-8 output: {exc}.",
            DiagnosticArea.TRACKS,
        )

    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as exc:
        _fatal(
            "INVALID_TABIT_JSON",
            f"Native TabIt JSON adapter emitted invalid JSON: {exc}.",
            DiagnosticArea.TRACKS,
        )

    if not isinstance(data, dict):
        _fatal("INVALID_TABIT_JSON", "Native TabIt JSON root must be an object.", DiagnosticArea.TRACKS)
    _validate_tabit_json(data)
    return data


def _validate_tabit_json(data: dict[str, Any]) -> None:
    schema_version = data.get("schemaVersion")
    if not _is_json_int(schema_version) or schema_version != SCHEMA_VERSION:
        _fatal(
            "UNSUPPORTED_TABIT_JSON_SCHEMA",
            f"Unsupported TabIt JSON schema version: {schema_version!r}.",
            DiagnosticArea.TRACKS,
        )

    _require_int(data, "versionNumber")

    header = data.get("header")
    metadata = data.get("metadata")
    body = data.get("body")
    if not isinstance(header, dict) or not isinstance(metadata, dict) or not isinstance(body, dict):
        _fatal("INVALID_TABIT_JSON", "TabIt JSON must contain header, metadata, and body objects.", DiagnosticArea.TRACKS)

    for field in ("versionNumber", "tempo1", "trackCount", "featureBitfield", "spaceCount"):
        _require_int(header, field)
    for field in ("barCount", "lastNonEmptySpace", "tempo2"):
        if field in header:
            _require_int(header, field)
    space_count = header["spaceCount"]

    metadata_tracks = metadata.get("tracks")
    body_tracks = body.get("tracks")
    if not isinstance(metadata_tracks, list) or not isinstance(body_tracks, list):
        _fatal("INVALID_TABIT_JSON", "TabIt JSON track collections must be arrays.", DiagnosticArea.TRACKS)
    if len(metadata_tracks) != len(body_tracks):
        _fatal(
            "TABIT_JSON_TRACK_MISMATCH",
            "TabIt JSON metadata/body track counts differ.",
            DiagnosticArea.TRACKS,
        )
    if header["trackCount"] != len(metadata_tracks):
        _fatal(
            "TABIT_JSON_TRACK_MISMATCH",
            "TabIt JSON header track count differs from metadata/body tracks.",
            DiagnosticArea.TRACKS,
        )

    for index, track in enumerate(metadata_tracks):
        _validate_metadata_track(track, index)
    for index, track in enumerate(body_tracks):
        _validate_body_track(track, index, space_count)
    _validate_array_map(body.get("barLines"), "body.barLines", 1, max_space=space_count, allow_space_at_end=True)


def _validate_metadata_track(track: Any, index: int) -> None:
    if not isinstance(track, dict):
        _fatal("INVALID_TABIT_JSON", f"metadata.tracks[{index}] must be an object.", DiagnosticArea.TRACKS)
    for field in ("stringCount", "cleanGuitar", "mutedGuitar", "volume", "topLineText", "bottomLineText", "drums"):
        _require_int(track, field, f"metadata.tracks[{index}]")
    for field in ("transposeHalfSteps", "midiChannel"):
        if field in track:
            _require_int(track, field, f"metadata.tracks[{index}]")
    tuning = track.get("tuningDeltas")
    if not isinstance(tuning, list) or len(tuning) != 8 or not all(_is_json_int(value) for value in tuning):
        _fatal("INVALID_TABIT_JSON", f"metadata.tracks[{index}].tuningDeltas must contain 8 integers.", DiagnosticArea.TRACKS)


def _validate_body_track(track: Any, index: int, space_count: int) -> None:
    if not isinstance(track, dict):
        _fatal("INVALID_TABIT_JSON", f"body.tracks[{index}] must be an object.", DiagnosticArea.TRACKS)
    _validate_array_map(track.get("notes"), f"body.tracks[{index}].notes", 20, max_space=space_count)
    if "trackEffectChanges" in track:
        _validate_effect_changes(track["trackEffectChanges"], f"body.tracks[{index}].trackEffectChanges", space_count)


def _validate_array_map(
    entries: Any,
    name: str,
    value_count: int,
    *,
    max_space: int,
    allow_space_at_end: bool = False,
) -> None:
    if not isinstance(entries, list):
        _fatal("INVALID_TABIT_JSON", f"{name} must be an array.", DiagnosticArea.TRACKS)
    seen_spaces: set[int] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            _fatal("INVALID_TABIT_JSON", f"{name}[{index}] must be an object.", DiagnosticArea.TRACKS)
        _require_int(entry, "space", f"{name}[{index}]")
        _validate_space(entry["space"], f"{name}[{index}].space", max_space, allow_space_at_end=allow_space_at_end)
        if entry["space"] in seen_spaces:
            _fatal("INVALID_TABIT_JSON", f"{name} contains duplicate space {entry['space']}.", DiagnosticArea.TRACKS)
        seen_spaces.add(entry["space"])
        values = entry.get("values")
        if not isinstance(values, list) or len(values) != value_count or not all(_is_json_int(value) for value in values):
            _fatal("INVALID_TABIT_JSON", f"{name}[{index}].values must contain {value_count} integers.", DiagnosticArea.TRACKS)


def _validate_effect_changes(entries: Any, name: str, space_count: int) -> None:
    if not isinstance(entries, list):
        _fatal("INVALID_TABIT_JSON", f"{name} must be an array.", DiagnosticArea.TRACKS)
    seen_spaces: set[int] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            _fatal("INVALID_TABIT_JSON", f"{name}[{index}] must be an object.", DiagnosticArea.TRACKS)
        _require_int(entry, "space", f"{name}[{index}]")
        _validate_space(entry["space"], f"{name}[{index}].space", space_count)
        if entry["space"] in seen_spaces:
            _fatal("INVALID_TABIT_JSON", f"{name} contains duplicate space {entry['space']}.", DiagnosticArea.TRACKS)
        seen_spaces.add(entry["space"])
        effects = entry.get("effects")
        if not isinstance(effects, list):
            _fatal("INVALID_TABIT_JSON", f"{name}[{index}].effects must be an array.", DiagnosticArea.TRACKS)
        for effect_index, effect in enumerate(effects):
            if not isinstance(effect, dict):
                _fatal("INVALID_TABIT_JSON", f"{name}[{index}].effects[{effect_index}] must be an object.", DiagnosticArea.TRACKS)
            _require_int(effect, "effect", f"{name}[{index}].effects[{effect_index}]")
            _require_int(effect, "value", f"{name}[{index}].effects[{effect_index}]")


def _require_int(data: dict[str, Any], field: str, prefix: str | None = None) -> None:
    if not _is_json_int(data.get(field)):
        name = f"{prefix}.{field}" if prefix else field
        _fatal("INVALID_TABIT_JSON", f"TabIt JSON field {name!r} must be an integer.", DiagnosticArea.TRACKS)


def _validate_space(space: int, name: str, max_space: int, *, allow_space_at_end: bool = False) -> None:
    upper_bound = max_space if allow_space_at_end else max_space - 1
    if space < 0 or space > upper_bound:
        _fatal("INVALID_TABIT_JSON", f"TabIt JSON field {name!r} is outside the song space range.", DiagnosticArea.TRACKS)


def _is_json_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _decode_process_output(output: bytes) -> str:
    return output.decode("utf-8", errors="replace")


def _fatal(code: str, message: str, area: DiagnosticArea) -> None:
    raise FatalConversionError(fatal_ambiguity(code, message, area=area))


__all__ = ["EXECUTABLE_ENV", "SCHEMA_VERSION", "default_tabit_to_json_path", "load_tabit_json"]
