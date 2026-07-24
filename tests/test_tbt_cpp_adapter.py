from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import pytest

from tabit_to_gp.tbt import cpp_adapter
from tabit_to_gp.tbt.cpp_adapter import default_tabit_to_json_path, load_tabit_json
from tabit_to_gp.tbt.cpp_adapter import _validate_tabit_json
from tabit_to_gp.errors import FatalConversionError


ROOT = Path(__file__).resolve().parents[1]
ROOT_TBT_FILES = tuple(sorted(ROOT.glob("*.tbt")))


def _adapter_path() -> Path:
    path = default_tabit_to_json_path()
    if not path.is_file():
        pytest.skip("native tabit-to-json adapter has not been built")
    return path


def test_default_adapter_path_uses_pyinstaller_meipass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    assert default_tabit_to_json_path() == tmp_path / ("tabit-to-json.exe" if sys.platform == "win32" else "tabit-to-json")


def test_default_adapter_path_uses_development_path_without_meipass(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)

    path = default_tabit_to_json_path()

    assert path.name == ("tabit-to-json.exe" if sys.platform == "win32" else "tabit-to-json")
    assert path.parent.name == "build"
    assert path.parent.parent.name == "native"
    assert path.parent.parent.parent.name == "src"


def test_default_adapter_path_uses_bundled_adapter(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    package_dir = tmp_path / "tabit_to_gp"
    adapter = package_dir / "native" / ("tabit-to-json.exe" if sys.platform == "win32" else "tabit-to-json")
    adapter.parent.mkdir(parents=True)
    adapter.touch()
    monkeypatch.setattr(cpp_adapter, "__file__", str(package_dir / "tbt" / "cpp_adapter.py"))
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)

    assert default_tabit_to_json_path() == adapter


@pytest.mark.parametrize("sample", ROOT_TBT_FILES, ids=lambda path: path.name)
def test_native_adapter_emits_valid_json_for_root_samples(sample: Path) -> None:
    data = load_tabit_json(sample, executable=_adapter_path())

    assert data["schemaVersion"] == 1
    assert data["versionString"] == "1.6"
    assert data["versionNumber"] == 0x6F
    assert data["metadata"]["tracks"]
    assert len(data["metadata"]["tracks"]) == len(data["body"]["tracks"])
    assert all(track["notes"] for track in data["body"]["tracks"])


def test_native_adapter_preserves_known_metadata_title() -> None:
    sample = ROOT / "mire.tbt"
    if not sample.is_file():
        pytest.skip("local sample mire.tbt is not available")

    data = load_tabit_json(sample, executable=_adapter_path())

    assert data["metadata"]["title"] == "Mire"


def test_adapter_accepts_escaped_non_ascii_metadata(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    adapter = tmp_path / "tabit-to-json"
    adapter.write_bytes(b"stub")
    source = tmp_path / "song.tbt"
    source.write_bytes(b"TBT")

    def fake_run(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(
            [],
            0,
            stdout=(
                b'{"schemaVersion":1,"versionNumber":111,"header":{"versionNumber":111,"tempo1":120,'
                b'"trackCount":1,"featureBitfield":0,"spaceCount":1},"metadata":{"title":"M\\u00edre",'
                b'"tracks":[{"stringCount":6,"cleanGuitar":29,"mutedGuitar":0,"volume":96,'
                b'"topLineText":0,"bottomLineText":0,"tuningDeltas":[0,0,0,0,0,0,0,0],"drums":0}]},'
                b'"body":{"barLines":[],"tracks":[{"notes":[]}]}}'
            ),
            stderr=b"",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    data = load_tabit_json(source, executable=adapter)

    assert data["metadata"]["title"] == "M\u00edre"


def test_adapter_rejects_non_utf8_output(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    adapter = tmp_path / "tabit-to-json"
    adapter.write_bytes(b"stub")
    source = tmp_path / "song.tbt"
    source.write_bytes(b"TBT")

    def fake_run(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess([], 0, stdout=b"\xff", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(FatalConversionError, match="INVALID_TABIT_JSON"):
        load_tabit_json(source, executable=adapter)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda data: data.pop("header"), "header"),
        (lambda data: data.update({"schemaVersion": True}), "UNSUPPORTED_TABIT_JSON_SCHEMA"),
        (lambda data: data["metadata"]["tracks"][0].pop("tuningDeltas"), "tuningDeltas"),
        (lambda data: data["metadata"]["tracks"][0]["tuningDeltas"].__setitem__(0, True), "tuningDeltas"),
        (lambda data: data["body"]["tracks"][0]["notes"][0]["values"].pop(), "20 integers"),
        (lambda data: data["body"]["tracks"][0]["notes"][0].update({"space": True}), "space"),
        (lambda data: data["body"]["tracks"][0]["notes"].append({"space": 0, "values": [0] * 20}), "duplicate space"),
        (lambda data: data["body"]["tracks"][0]["notes"][0].update({"space": 1}), "outside the song space range"),
        (lambda data: data["header"].update({"trackCount": 2}), "TABIT_JSON_TRACK_MISMATCH"),
        (lambda data: data["body"].update({"barLines": None}), "body.barLines"),
    ],
)
def test_validate_tabit_json_rejects_malformed_consumed_fields(mutation, message: str) -> None:
    data = _minimal_tabit_json()
    mutation(data)

    with pytest.raises(FatalConversionError) as excinfo:
        _validate_tabit_json(data)

    assert message in str(excinfo.value)


def _minimal_tabit_json() -> dict:
    return {
        "schemaVersion": 1,
        "versionNumber": 0x6F,
        "header": {
            "versionNumber": 0x6F,
            "tempo1": 120,
            "trackCount": 1,
            "featureBitfield": 0,
            "spaceCount": 1,
        },
        "metadata": {
            "tracks": [
                {
                    "stringCount": 6,
                    "cleanGuitar": 29,
                    "mutedGuitar": 0,
                    "volume": 96,
                    "topLineText": 0,
                    "bottomLineText": 0,
                    "tuningDeltas": [0, 0, 0, 0, 0, 0, 0, 0],
                    "drums": 0,
                }
            ]
        },
        "body": {"barLines": [], "tracks": [{"notes": [{"space": 0, "values": [0] * 20}]}]},
    }
