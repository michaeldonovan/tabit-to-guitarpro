# tabit-to-gp

Python CLI for converting Tabit `.tbt` files to Guitar Pro 5 (`.gp5`) output.

## Status

The GP5 writer, CLI failure/overwrite behavior, and TabIt 1.6 (`0x6f`) semantic parser path are implemented. `native/tabit-to-json` provides a pinned C++ adapter around `bostick/tbt-parser`; Python maps that JSON into the neutral model and writes readable GP5 files for local `.tbt` samples.

Current conversion scope is intentionally conservative. Required musical semantics that are not understood are fatal diagnostics rather than best-effort output. Unsupported TabIt versions, unknown note values, muted notes, unsupported string effects, unknown barline/repeat forms, and mid-song tempo changes stop conversion. Initial tempo, fretted/percussion notes, known `soft` and slide-in string effects, instrument changes, measure timing, and understood repeat start/end/first-ending metadata are mapped.

Repository sample `.tbt` files are not redistributed in packaged binaries, workflow artifacts, or release assets.

## Usage

```bash
tabit-to-gp path/to/song.tbt
```

By default this writes `path/to/song.gp5` next to the input file.

```bash
tabit-to-gp --force path/to/song.tbt
tabit-to-gp --track 4 path/to/song.tbt
tabit-to-gp --no-infer-repeats path/to/song.tbt
tabit-to-gp --version
```

Use `--force` to overwrite an existing output file. Use `--track N` to extract only a 1-based track number before conversion. Use `--no-infer-repeats` to disable inferred repeat collapsing.

## Install Downloaded Binaries

Download the executable for your platform from a workflow artifact or GitHub Release, then place it somewhere on `PATH`.

```bash
chmod +x tabit-to-gp
mkdir -p ~/bin
mv tabit-to-gp ~/bin/tabit-to-gp
tabit-to-gp --help
```

Binaries are unsigned unless a future signing workflow is added. macOS may show Gatekeeper warnings, and Windows may show SmartScreen warnings.

## Install From Source

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .[test]
```

## Native Adapter

The native adapter must be built before parsing real `.tbt` files from a source checkout unless `tabit_TO_JSON` points at another compatible adapter executable.

```bash
cmake -S native -B native/build
cmake --build native/build
```

The default development adapter path is `native/build/tabit-to-json` on Linux/macOS and `native/build/tabit-to-json.exe` on Windows.

```bash
tabit_TO_JSON=/path/to/tabit-to-json tabit-to-gp path/to/song.tbt
```

Packaged executables bundle the native adapter and do not require `tabit_TO_JSON`.

## Build A Single Executable

```bash
python -m pip install -e .[package]
python scripts/build_executable.py
```

The output is `dist/tabit-to-gp` on Linux/macOS and `dist/tabit-to-gp.exe` on Windows. The build script configures and builds the native adapter, then runs PyInstaller using `packaging/tabit-to-gp.spec`.

Use `--skip-native-build` when `native/build/tabit-to-json` already exists.

## GitHub Actions

Pushes and pull requests to `main` build the native adapter and run tests on Ubuntu. Pushes to `main` also package OS-specific executables on Ubuntu, macOS, and Windows, smoke-test `--help`, check distribution payloads for forbidden sample files, generate SHA256 checksum files, and upload workflow artifacts.

Pushed `v*` tags run the release workflow, build and test each platform, package executables, generate checksums, and upload GitHub Release assets.

## Supported Platforms

CI builds binary artifacts for these runner platforms:

- `ubuntu-latest` with the runner CPU architecture
- `macos-latest` with the runner CPU architecture
- `windows-latest` with the runner CPU architecture

macOS binaries are not notarized or signed. Windows binaries are not signed.

## Development

```bash
python -m pytest
PYTHONPATH=src python -m tabit_to_gp.cli --help
```

## Layout

- `src/tabit_to_gp/`: package source
- `native/`: C++ Tabit JSON adapter using pinned `bostick/tbt-parser`
- `fixtures/`: fixture documentation; `.tbt` samples are not distributed publicly
- `tests/`: parser, CLI, writer, packaging, and adapter tests
- `scripts/`: local packaging, checksum, and distribution safety helpers
- `packaging/`: PyInstaller spec
- `.github/workflows/`: CI and release workflows
