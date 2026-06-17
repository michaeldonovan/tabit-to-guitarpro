from __future__ import annotations

import argparse
import hashlib
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write SHA256 checksum files for distribution assets.")
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args(argv)

    for path in args.paths:
        write_checksum(path)
    return 0


def write_checksum(path: Path) -> Path:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    checksum_path = path.with_name(f"{path.name}.sha256")
    checksum_path.write_text(f"{digest}  {path.name}\n", encoding="utf-8")
    return checksum_path


if __name__ == "__main__":
    raise SystemExit(main())
