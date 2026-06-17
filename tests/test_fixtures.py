from __future__ import annotations

from pathlib import Path


def test_no_tbt_fixtures_are_distributed() -> None:
    root = Path(__file__).resolve().parents[1]

    assert not list((root / "fixtures").glob("**/*.tbt"))
