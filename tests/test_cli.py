from __future__ import annotations

from pathlib import Path
from importlib.metadata import PackageNotFoundError, version

import guitarpro
import pytest

from tabit_to_gp.cli import main


ROOT = Path(__file__).resolve().parents[1]
ROOT_TBT_FILES = tuple(sorted(ROOT.glob("*.tbt")))


def _local_sample(name: str) -> Path:
    path = ROOT / name
    if not path.is_file():
        pytest.skip(f"local sample {name} is not available")
    return path


def test_cli_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])

    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert "Convert a Tabit .tbt file to Guitar Pro output." in captured.out
    assert "--no-infer-repeats" in captured.out
    assert "--track" in captured.out


def test_cli_no_args_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    captured = capsys.readouterr()
    assert "usage:" in captured.out


def test_cli_version_matches_package_metadata(capsys: pytest.CaptureFixture[str]) -> None:
    try:
        expected_version = version("tabit-to-gp")
    except PackageNotFoundError:
        pytest.skip("tabit-to-gp package metadata is not installed")

    assert main(["--version"]) == 0

    captured = capsys.readouterr()
    assert captured.out == f"tabit-to-gp {expected_version}\n"


def test_cli_refuses_existing_output_without_force(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_path = tmp_path / "song.tbt"
    output_path = tmp_path / "song.gp5"
    input_path.write_bytes(b"not parsed before overwrite check")
    output_path.write_bytes(b"existing")

    assert main([str(input_path)]) == 1

    captured = capsys.readouterr()
    assert "use --force to overwrite" in captured.err
    assert output_path.read_bytes() == b"existing"


def test_cli_writes_gp5_for_fixture(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_path = tmp_path / "song.tbt"
    output_path = tmp_path / "song.gp5"
    input_path.write_bytes(_local_sample("vile.tbt").read_bytes())

    assert main([str(input_path)]) == 0

    captured = capsys.readouterr()
    assert f"wrote {output_path}" in captured.out
    assert output_path.exists()
    parsed = guitarpro.parse(output_path)
    assert len(parsed.tracks) == 6
    durations = {
        beat.duration.value
        for track in parsed.tracks
        for measure in track.measures
        for beat in measure.voices[0].beats
    }
    assert 16 in durations
    assert durations & {1, 2, 4, 8}
    _validate_guitar_pro_compatibility(parsed)


def test_cli_extracts_single_track_before_inferring_repeats(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_path = tmp_path / "song.tbt"
    output_path = tmp_path / "song-track4.gp5"
    input_path.write_bytes(_local_sample("vile.tbt").read_bytes())

    assert main(["--track", "4", str(input_path)]) == 0

    captured = capsys.readouterr()
    assert f"wrote {output_path}" in captured.out
    parsed = guitarpro.parse(output_path)
    assert [track.name for track in parsed.tracks] == ["Track 4"]
    assert len(parsed.measureHeaders) < 181
    assert any(header.isRepeatOpen for header in parsed.measureHeaders)
    assert {header.repeatClose for header in parsed.measureHeaders if header.repeatClose > 0} >= {2, 3, 6, 8}
    _validate_guitar_pro_compatibility(parsed)


def test_cli_rejects_missing_track(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_path = tmp_path / "song.tbt"
    output_path = tmp_path / "song-track7.gp5"
    input_path.write_bytes(_local_sample("vile.tbt").read_bytes())

    assert main(["--track", "7", str(input_path)]) == 1

    captured = capsys.readouterr()
    assert "track 7 does not exist; song has 6 tracks" in captured.err
    assert not output_path.exists()


@pytest.mark.parametrize("sample", ROOT_TBT_FILES, ids=lambda path: path.name)
def test_cli_writes_gp5_for_all_root_samples(
    sample: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_path = tmp_path / sample.name
    output_path = input_path.with_suffix(".gp5")
    input_path.write_bytes(sample.read_bytes())

    assert main([str(input_path)]) == 0

    captured = capsys.readouterr()
    assert f"wrote {output_path}" in captured.out
    assert output_path.exists()
    assert output_path.stat().st_size > 0
    parsed = guitarpro.parse(output_path)
    assert parsed.tracks
    _validate_guitar_pro_compatibility(parsed)


def _validate_guitar_pro_compatibility(song: guitarpro.models.Song) -> None:
    for header in song.measureHeaders:
        repeat_close = getattr(header, "repeatClose", 0)
        closes_repeat = repeat_close not in (-1, 0)
        assert not (header.isRepeatOpen and closes_repeat), (
            "Guitar Pro rejects measure headers that open and close a repeat on the same measure"
        )
    for track in song.tracks:
        assert all(0 <= string.value <= 127 for string in track.strings)
