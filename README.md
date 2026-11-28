<div align="center">

<img src="logo.png" width="110" alt="dirsize logo" />

<h1>dirsize</h1>

<p>Fast, zero-dependency disk usage summarizer with Unicode proportion bars, item counts, tree depth, and JSON output.</p>

<p>
  <a href="https://github.com/Hinikaa/dirsize/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Hinikaa/dirsize/ci.yml?branch=main&style=flat-square&logo=githubactions&logoColor=white&label=CI&color=e0af68" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-565f89?style=flat-square" alt="Linux | macOS" />
</p>

![dirsize demo](demo.gif)

</div>

## What is dirsize?

`dirsize` is a single-file, stdlib-only Python CLI that replaces squinting at raw `du -sh * | sort -hr` pipelines. It scans a directory once with `os.scandir`, summarizes each entry with base-1024 human units, an eighth-block Unicode proportion bar, percentage share, and recursive file/subdirectory counts — while safely skipping symlinks and unreadable paths instead of crashing or looping.

## Install

Run directly with Python 3.10+ (no dependencies to install):

```bash
git clone https://github.com/Hinikaa/dirsize.git
cd dirsize
python3 dirsize.py .
```

Or install the `dirsize` command onto your `PATH` via `pip` / `pipx`:

```bash
pip install .
# or isolated:
pipx install .
```

## Quick tour

Default summary (largest entries first, dotfiles hidden):

```text
$ python3 dirsize.py . --no-color
   37.8K  ███████▋░░░░░░░░   47.7%  demo.gif         (file)
   15.7K  ███▏░░░░░░░░░░░░   19.8%  dirsize.py       (file)
   10.7K  ██▏░░░░░░░░░░░░░   13.5%  test_dirsize.py  (file)
    7.9K  █▋░░░░░░░░░░░░░░   10.0%  logo.png         (file)
    4.8K  █░░░░░░░░░░░░░░░    6.1%  README.md        (file)
    1.2K  ▎░░░░░░░░░░░░░░░    1.6%  pyproject.toml   (file)
    1.0K  ▎░░░░░░░░░░░░░░░    1.3%  LICENSE          (file)
─────────────────────────────────────────────────────────────────────
   total  79.1K  (7 files, 0 dirs)
```

Include dotfiles, inspect nested depth (`-d 2`), and exclude noisy trees:

```text
$ python3 dirsize.py . -a -d 2 --exclude .git --sort count --top 6 --no-color
    607B  ▏░░░░░░░░░░░░░░░    0.7%  .github/         (1 file, 1 dir)
    607B  ▏░░░░░░░░░░░░░░░    0.7%  └─ workflows/    (1 file)
   37.8K  ███████▋░░░░░░░░   47.3%  demo.gif         (file)
   15.7K  ███▏░░░░░░░░░░░░   19.7%  dirsize.py       (file)
   10.7K  ██▏░░░░░░░░░░░░░   13.4%  test_dirsize.py  (file)
    7.9K  █▋░░░░░░░░░░░░░░    9.9%  logo.png         (file)
    4.8K  █░░░░░░░░░░░░░░░    6.0%  README.md        (file)
─────────────────────────────────────────────────────────────────────
   total  79.8K  (9 files, 2 dirs) [top 6 of 9]
```

Emit machine-readable JSON for scripts and CI checks (`python3 dirsize.py . --top 3 --json`):

```json
{
  "path": ".",
  "total_bytes": 80991,
  "total_human": "79.1K",
  "total_files": 7,
  "total_dirs": 0,
  "total_entries": 7,
  "depth": 1,
  "sort": "size",
  "entries": [
    {
      "name": "demo.gif",
      "path": "./demo.gif",
      "kind": "file",
      "size_bytes": 38668,
      "size_human": "37.8K",
      "percent": 47.74,
      "files": 1,
      "dirs": 0
    },
    {
      "name": "dirsize.py",
      "path": "./dirsize.py",
      "kind": "file",
      "size_bytes": 16060,
      "size_human": "15.7K",
      "percent": 19.83,
      "files": 1,
      "dirs": 0
    },
    {
      "name": "test_dirsize.py",
      "path": "./test_dirsize.py",
      "kind": "file",
      "size_bytes": 10973,
      "size_human": "10.7K",
      "percent": 13.55,
      "files": 1,
      "dirs": 0
    }
  ]
}
```

## Options & reference

| Flag | Description | Default |
| :--- | :--- | :--- |
| `path` | Target directory to summarize | `.` |
| `-d`, `--depth N` | Directory tree depth to display | `1` |
| `-n`, `--top N` | Show only the top `N` entries per level | all |
| `-a`, `--all` | Include dotfiles and hidden directories | `false` |
| `--sort MODE` | Sort by `size`, `name`, or `count` | `size` |
| `--exclude GLOB` | Exclude entries matching glob pattern (repeatable) | none |
| `--bytes` | Print raw byte counts instead of human units | `false` |
| `--json` | Emit structured JSON output | `false` |
| `--no-color` | Disable ANSI colors (also respects `NO_COLOR`) | auto |
| `-V`, `--version` | Show version and exit | — |
| `-h`, `--help` | Show help message and exit | — |

Environment variables:
- `NO_COLOR`: any non-empty value disables ANSI escape sequences.
- `FORCE_COLOR`: any non-empty value forces ANSI colors when piped (unless `--no-color` or `NO_COLOR` is set).

## What dirsize doesn't do

- **Interactive TUI browsing or deletion** — `dirsize` prints a snapshot and exits cleanly so you can pipe or inspect it anywhere; use `ncdu` or `dua i` if you want an interactive ncurses browser.
- **Following symlinks** — symlinked files and directories are reported as `0B (symlink)` and never traversed, preventing infinite loops and double-counting across mount points.
- **Filesystem block / apparent-vs-allocated accounting** — reports logical `st_size` byte totals rather than sparse-file 512-byte disk blocks.

## How it compares

| Tool | Runtime / Install | Proportion bars | Tree depth | JSON output | Symlink-safe |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **`dirsize`** | Python 3.10+ stdlib (1 file) | Yes | Yes (`-d`) | Yes (`--json`) | Yes |
| `du -sh * \| sort -hr` | Coreutils | No | Flag-awkward | No | Needs care |
| `ncdu` | Compiled C binary (TUI) | ASCII | Interactive | Export only | Configurable |
| `dust` | Compiled Rust binary | Yes | Yes | No | Configurable |

## Under the hood

- **Single-pass `os.scandir` traversal**: uses `DirEntry.is_dir(follow_symlinks=False)` and `DirEntry.stat(follow_symlinks=False)` inside `with os.scandir(...)` context managers so file descriptors close promptly and extra `stat` syscalls are minimized.
- **Eighth-block bar quantization**: `render_bar()` maps `entry.size / total_size` onto 16 cells of `" ▏▎▍▌▋▊▉█"` (`128` sub-steps) with `"░"` padding for remaining width.
- **Graceful error resilience**: `OSError` (permission denied, broken symlinks, files deleted mid-scan) skips only the unreadable entry rather than aborting the scan.
- **Zero third-party runtime dependencies**: runs anywhere Python 3.10+ is available, and ships a `pyproject.toml` console script entrypoint (`dirsize:main`).

## License

MIT — see [`LICENSE`](LICENSE).
