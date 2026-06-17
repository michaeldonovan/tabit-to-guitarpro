from __future__ import annotations

import hashlib
from pathlib import Path

from scripts.check_distribution_artifact import is_forbidden, main as check_distribution_main
from scripts.write_checksums import write_checksum


def test_write_checksums_writes_sha256_file(tmp_path: Path) -> None:
    asset = tmp_path / "tabit-to-gp"
    asset.write_bytes(b"known bytes")

    checksum_path = write_checksum(asset)

    expected = hashlib.sha256(b"known bytes").hexdigest()
    assert checksum_path == tmp_path / "tabit-to-gp.sha256"
    assert checksum_path.read_text(encoding="utf-8") == f"{expected}  tabit-to-gp\n"


def test_check_distribution_artifact_allows_executable(tmp_path: Path) -> None:
    asset = tmp_path / "tabit-to-gp"
    asset.write_bytes(b"binary")

    assert check_distribution_main([str(asset)]) == 0
    assert not is_forbidden(asset)


def test_check_distribution_artifact_rejects_tbt_files(tmp_path: Path) -> None:
    sample = tmp_path / "song.tbt"
    sample.write_bytes(b"sample")

    assert check_distribution_main([str(sample)]) == 1
    assert is_forbidden(sample)


def test_check_distribution_artifact_rejects_gp5_files(tmp_path: Path) -> None:
    output = tmp_path / "song.gp5"
    output.write_bytes(b"sample")

    assert check_distribution_main([str(output)]) == 1
    assert is_forbidden(output)


def test_check_distribution_artifact_rejects_cache_directories(tmp_path: Path) -> None:
    cache_file = tmp_path / "__pycache__" / "module.pyc"
    cache_file.parent.mkdir()
    cache_file.write_bytes(b"cache")

    assert check_distribution_main([str(tmp_path)]) == 1
    assert is_forbidden(cache_file)


def test_check_distribution_artifact_rejects_root_sample_names(tmp_path: Path) -> None:
    sample = tmp_path / "vile.gp"
    sample.write_bytes(b"sample")

    assert check_distribution_main([str(sample)]) == 1
    assert is_forbidden(sample)
