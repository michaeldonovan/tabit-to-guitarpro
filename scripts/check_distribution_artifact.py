from __future__ import annotations

import argparse
from pathlib import Path


FORBIDDEN_SUFFIXES = {".tbt", ".gp5"}
FORBIDDEN_NAMES = {
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "mire.tbt",
    "ogre.tbt",
    "thirst.tbt",
    "unending.tbt",
    "vile.gp",
    "vile.gp5",
    "vile.tbt",
    "vile-track4.gp5",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fail when distribution payloads contain forbidden files.")
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args(argv)

    forbidden = [path for root in args.paths for path in _iter_paths(root) if is_forbidden(path)]
    if forbidden:
        for path in forbidden:
            print(f"forbidden distribution artifact path: {path}")
        return 1
    return 0


def is_forbidden(path: Path) -> bool:
    parts = set(path.parts)
    lowered_name = path.name.lower()
    lowered_parts = {part.lower() for part in parts}
    if path.suffix.lower() in FORBIDDEN_SUFFIXES:
        return True
    if lowered_name in FORBIDDEN_NAMES:
        return True
    if lowered_parts & FORBIDDEN_NAMES:
        return True
    return _contains_native_build(path)


def _iter_paths(root: Path) -> list[Path]:
    if not root.exists():
        raise FileNotFoundError(root)
    if root.is_dir():
        return [path for path in root.rglob("*")]
    return [root]


def _contains_native_build(path: Path) -> bool:
    lowered = [part.lower() for part in path.parts]
    return any(part == "native" and index + 1 < len(lowered) and lowered[index + 1] == "build" for index, part in enumerate(lowered))


if __name__ == "__main__":
    raise SystemExit(main())
