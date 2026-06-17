# AGENTS.md

## Commands

- Run all Python commands through `uv` so they use the project virtual environment, e.g. `uv run python -m pytest`.
- Setup from a fresh checkout: `uv venv && uv pip install --upgrade pip && uv pip install -e .[test]`.
- Build the native Tabit JSON adapter when parser-adapter tests are needed: `cmake -S native -B native/build && cmake --build native/build`.
- Full verification currently used in this repo: `uv run python -m pytest` after dependencies are installed.
- Run one test file or case with pytest selectors, e.g. `rtk pytest tests/test_gp_writer.py::test_write_gp_single_track_song_round_trips`.
- Direct CLI smoke check without installing the console script: `PYTHONPATH=src uv run python -m tabit_to_gp.cli --help`.
- GitHub Actions CI runs tests and packaging checks. There is no lint, formatter, or typecheck config at the moment; do not invent those gates.

## Project Shape

- This is a Python `src/` layout package (`src/tabit_to_gp`) with a console script entrypoint `tabit-to-gp = tabit_to_gp.cli:main`.
- `tests/conftest.py` prepends `src/` to `sys.path`, so tests can run without an editable install if dependencies are present.
- `src/tabit_to_gp/tbt/` owns Tabit parsing and the neutral model; `src/tabit_to_gp/gp/` owns PyGuitarPro mapping/writing.
- `native/` owns the C++ `tabit-to-json` adapter that uses pinned `bostick/tbt-parser` output as the source for semantic parser work.
- The CLI handles help/version/no-arg paths, overwrite protection, parser diagnostics, no-output-on-failure, and GP5 conversion for local private TabIt 1.6 (`0x6f`) samples when present.

## Conversion Constraints

- Do not guess required musical content. Ambiguity in notes, timing, tracks, percussion, tempo, time signatures, or tuning should be a fatal diagnostic, not a best-effort conversion.
- Warnings are reserved for unsupported non-musical details that can be safely ignored without changing required musical content.
- `parse_tbt()` uses the native `tabit-to-json` adapter plus Python semantic mapping for TabIt 1.6 (`0x6f`) files; unsupported required musical semantics should remain fatal rather than guessed.
- Known `.tbt` low-level facts are tested against local private samples when present; no `.tbt` fixtures are distributed publicly.
- The GP writer targets GP5 via PyGuitarPro with `GP5_VERSION = (5, 1, 0)` and is tested by writing then reading back with `guitarpro.parse()`.

## Fixtures

- Root `.tbt` files (`vile.tbt`, `mire.tbt`, `ogre.tbt`, `thirst.tbt`, `unending.tbt`) are local private candidates, not proven safe fixture corpus material, and are ignored by git.
- `fixtures/README.md` documents that no `.tbt` fixtures are distributed publicly.
