# tabit-to-gp

`tabit-to-gp` converts Tabit `.tbt` tablature files to Guitar Pro 5 `.gp5` files.

The converter is intentionally small: a native adapter uses the excellent open source [`bostick/tbt-parser`](https://github.com/bostick/tbt-parser) project to decode Tabit files, Python maps the parsed data into a neutral model, and [`PyGuitarPro`](https://github.com/Perlence/PyGuitarPro) writes the final GP5 output.

## Usage

Use the packaged `tabit-to-gp` executable from your shell.

Basic conversion:

```bash
tabit-to-gp path/to/song.tbt
```

This writes `path/to/song.gp5` next to the input file.

Overwrite an existing output file:

```bash
tabit-to-gp --force path/to/song.tbt
```

Convert a single 1-based track:

```bash
tabit-to-gp --track 4 path/to/song.tbt
```

Disable inferred repeat collapsing:

```bash
tabit-to-gp --no-infer-repeats path/to/song.tbt
```

Print version information:

```bash
tabit-to-gp --version
```

## Build

Use `task` as the project entrypoint:

```bash
task build-native
task test
task build
```

`task build-native` builds the C++ adapter in `src/native/build`. `task test` installs Python test dependencies, builds the adapter, and runs `pytest`. `task build` installs package dependencies, builds the native adapter, then runs PyInstaller to create `dist/tabit-to-gp` on Linux/macOS or `dist/tabit-to-gp.exe` on Windows. Generated outputs are declared in `Taskfile.yml`, so unchanged tasks are skipped.
