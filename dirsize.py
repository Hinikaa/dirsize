#!/usr/bin/env python3
"""du-like disk usage summarizer: sorted directory sizes, bars, counts, and JSON."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import fnmatch
import json
import os
import sys
from typing import Any

__version__ = "0.2.0"

_BAR_BLOCKS = " ▏▎▍▌▋▊▉█"
_BAR_WIDTH = 16


@dataclass
class EntryStats:
    """Aggregated disk usage and item counts for a filesystem entry."""

    name: str
    path: str
    kind: str  # "dir", "file", or "symlink"
    size: int
    files: int
    dirs: int
    children: list[EntryStats] = field(default_factory=list)


def human(size: float) -> str:
    """Format a byte count using base-1024 human-readable units."""
    for unit in ("B", "K", "M", "G", "T"):
        if size < 1024:
            return f"{size:.0f}{unit}" if unit == "B" else f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}P"


def dir_size(path: str) -> int:
    """Return total byte size of all regular files under path, skipping symlinks."""
    total = 0
    with os.scandir(path) as it:
        for entry in it:
            try:
                if entry.is_symlink():
                    continue  # don't follow symlinks into other trees or loops
                if entry.is_dir(follow_symlinks=False):
                    total += dir_size(entry.path)
                else:
                    total += entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue  # permission denied, vanished mid-scan, etc.
    return total


def _is_excluded(name: str, rel_path: str, excludes: list[str]) -> bool:
    """Return True if an entry name or relative path matches any exclude glob."""
    for pattern in excludes:
        if fnmatch.fnmatch(name, pattern):
            return True
        if ("/" in pattern or os.sep in pattern) and fnmatch.fnmatch(rel_path, pattern):
            return True
    return False


def _scan_dir_recursive(
    path: str,
    rel_prefix: str,
    include_all: bool,
    excludes: list[str],
    collect_depth: int,
) -> tuple[int, int, int, list[EntryStats]]:
    """Scan a directory recursively, returning (size, files, dirs, children)."""
    total_size = 0
    total_files = 0
    total_dirs = 0
    children: list[EntryStats] = []

    try:
        scandir_ctx = os.scandir(path)
    except OSError:
        return 0, 0, 0, []

    with scandir_ctx as it:
        for entry in it:
            name = entry.name
            if not include_all and name.startswith("."):
                continue
            rel_path = f"{rel_prefix}/{name}" if rel_prefix else name
            if _is_excluded(name, rel_path, excludes):
                continue

            try:
                if entry.is_symlink():
                    node = EntryStats(
                        name=name,
                        path=entry.path,
                        kind="symlink",
                        size=0,
                        files=0,
                        dirs=0,
                    )
                elif entry.is_dir(follow_symlinks=False):
                    sub_collect = max(0, collect_depth - 1)
                    sub_size, sub_files, sub_dirs, sub_children = _scan_dir_recursive(
                        entry.path,
                        rel_path,
                        include_all,
                        excludes,
                        sub_collect,
                    )
                    total_size += sub_size
                    total_files += sub_files
                    total_dirs += 1 + sub_dirs
                    node = EntryStats(
                        name=name,
                        path=entry.path,
                        kind="dir",
                        size=sub_size,
                        files=sub_files,
                        dirs=sub_dirs,
                        children=sub_children if collect_depth > 0 else [],
                    )
                else:
                    file_size = entry.stat(follow_symlinks=False).st_size
                    total_size += file_size
                    total_files += 1
                    node = EntryStats(
                        name=name,
                        path=entry.path,
                        kind="file",
                        size=file_size,
                        files=1,
                        dirs=0,
                    )
            except OSError:
                continue

            if collect_depth > 0:
                children.append(node)

    return total_size, total_files, total_dirs, children


def _sort_key(entry: EntryStats, mode: str) -> tuple[Any, ...]:
    """Build sort key for EntryStats according to sort mode."""
    if mode == "name":
        return (entry.name.lower(), entry.name)
    if mode == "count":
        item_count = entry.files + entry.dirs
        return (-item_count, -entry.size, entry.name.lower(), entry.name)
    return (-entry.size, entry.name.lower(), entry.name)


def _sort_and_limit(
    entries: list[EntryStats],
    sort_mode: str,
    top: int | None,
) -> list[EntryStats]:
    """Sort entries recursively and optionally slice each level to top N."""
    ordered = sorted(entries, key=lambda e: _sort_key(e, sort_mode))
    if top is not None:
        ordered = ordered[:top]
    for entry in ordered:
        if entry.children:
            entry.children = _sort_and_limit(entry.children, sort_mode, top)
    return ordered


def scan_directory(
    path: str,
    *,
    depth: int = 1,
    include_all: bool = False,
    excludes: list[str] | None = None,
    sort_mode: str = "size",
    top: int | None = None,
) -> tuple[int, int, int, int, list[EntryStats]]:
    """Scan path and return (total_bytes, total_files, total_dirs, total_entries, entries)."""
    exclude_list = excludes or []
    total_size, total_files, total_dirs, children = _scan_dir_recursive(
        path,
        "",
        include_all,
        exclude_list,
        depth,
    )
    total_entries = len(children)
    ordered = _sort_and_limit(children, sort_mode, top)
    return total_size, total_files, total_dirs, total_entries, ordered


def render_bar(fraction: float, width: int = _BAR_WIDTH) -> tuple[str, str]:
    """Return (filled_part, empty_part) of a Unicode proportion bar."""
    clamped = max(0.0, min(1.0, fraction))
    if clamped == 0.0:
        return "", "░" * width
    eighths = max(1, min(width * 8, round(clamped * width * 8)))
    full, rem = divmod(eighths, 8)
    filled = "█" * full
    if rem > 0 and full < width:
        filled += _BAR_BLOCKS[rem]
    empty = "░" * (width - len(filled))
    return filled, empty


def _should_use_color(no_color_flag: bool) -> bool:
    """Determine whether ANSI color sequences should be emitted."""
    if no_color_flag:
        return False
    if os.environ.get("NO_COLOR", "") != "":
        return False
    if os.environ.get("TERM") == "dumb":
        return False
    if os.environ.get("FORCE_COLOR", "") != "":
        return True
    return sys.stdout.isatty()


def _paint(text: str, code: str, use_color: bool) -> str:
    """Wrap text in an ANSI SGR sequence when color is enabled."""
    if not use_color or not text:
        return text
    return f"\x1b[{code}m{text}\x1b[0m"


def _format_counts(entry: EntryStats) -> str:
    """Format file and subdirectory count summary for a single entry."""
    if entry.kind == "symlink":
        return "symlink"
    if entry.kind == "file":
        return "file"
    f_label = "file" if entry.files == 1 else "files"
    d_label = "dir" if entry.dirs == 1 else "dirs"
    if entry.dirs > 0:
        return f"{entry.files} {f_label}, {entry.dirs} {d_label}"
    return f"{entry.files} {f_label}"


def _display_name(entry: EntryStats) -> str:
    """Format entry name with trailing indicator for directories and symlinks."""
    if entry.kind == "dir":
        return f"{entry.name}/"
    if entry.kind == "symlink":
        return f"{entry.name}@"
    return entry.name


def _flatten_rows(
    entries: list[EntryStats],
    prefix: str = "",
    is_root: bool = True,
) -> list[tuple[EntryStats, str]]:
    """Flatten nested entries with tree-drawing prefixes for aligned rendering."""
    rows: list[tuple[EntryStats, str]] = []
    for idx, entry in enumerate(entries):
        last = idx == len(entries) - 1
        if is_root:
            connector = ""
            child_prefix = ""
        else:
            connector = "└─ " if last else "├─ "
            child_prefix = prefix + ("   " if last else "│  ")
        rows.append((entry, prefix + connector))
        if entry.children:
            rows.extend(_flatten_rows(entry.children, child_prefix, is_root=False))
    return rows


def format_human_output(
    total_size: int,
    total_files: int,
    total_dirs: int,
    total_entries: int,
    entries: list[EntryStats],
    *,
    show_bytes: bool = False,
    use_color: bool = False,
    top: int | None = None,
) -> str:
    """Render entries, Unicode proportion bars, counts, and totals as text."""
    rows = _flatten_rows(entries)
    if not rows:
        total_str = str(total_size) if show_bytes else human(total_size)
        return f"{'total':>8}  {total_str}  (empty)"

    size_texts = [str(e.size) if show_bytes else human(e.size) for e, _ in rows]
    size_col_w = max(8, max(len(s) for s in size_texts))
    label_texts = [f"{tree_pfx}{_display_name(e)}" for e, tree_pfx in rows]
    name_col_w = min(38, max(12, max(len(lbl) for lbl in label_texts)))

    lines: list[str] = []
    for (entry, tree_pfx), size_txt in zip(rows, size_texts):
        fraction = (entry.size / total_size) if total_size > 0 else 0.0
        pct_txt = f"{fraction * 100:5.1f}%"
        filled, empty = render_bar(fraction)

        size_padded = f"{size_txt:>{size_col_w}}"
        size_styled = _paint(size_padded, "1;33", use_color)
        bar_styled = _paint(filled, "33", use_color) + _paint(empty, "90", use_color)
        pct_styled = _paint(pct_txt, "90", use_color)

        disp_name = _display_name(entry)
        raw_label = f"{tree_pfx}{disp_name}"
        pad_spaces = " " * max(2, name_col_w - len(raw_label) + 2)

        if entry.kind == "dir":
            name_styled = _paint(disp_name, "1;34", use_color)
        elif entry.kind == "symlink":
            name_styled = _paint(disp_name, "36", use_color)
        else:
            name_styled = _paint(disp_name, "37", use_color)

        pfx_styled = _paint(tree_pfx, "90", use_color)
        counts_styled = _paint(f"({_format_counts(entry)})", "90", use_color)

        lines.append(
            f"{size_styled}  {bar_styled}  {pct_styled}  {pfx_styled}{name_styled}{pad_spaces}{counts_styled}"
        )

    rule_w = size_col_w + 2 + _BAR_WIDTH + 2 + 6 + 2 + name_col_w + 18
    lines.append(_paint("─" * min(78, rule_w), "90", use_color))

    total_str = str(total_size) if show_bytes else human(total_size)
    f_word = "file" if total_files == 1 else "files"
    d_word = "dir" if total_dirs == 1 else "dirs"
    summary = f"({total_files} {f_word}, {total_dirs} {d_word})"
    if top is not None and total_entries > len(entries):
        summary += f" [top {len(entries)} of {total_entries}]"

    total_label = _paint(f"{'total':>{size_col_w}}", "1;33", use_color)
    total_val = _paint(total_str, "1;37", use_color)
    summary_styled = _paint(summary, "90", use_color)
    lines.append(f"{total_label}  {total_val}  {summary_styled}")
    return "\n".join(lines)


def _entry_to_dict(entry: EntryStats, total_size: int) -> dict[str, Any]:
    """Convert an EntryStats node to a JSON-serializable dictionary."""
    pct = round((entry.size / total_size) * 100, 2) if total_size > 0 else 0.0
    data: dict[str, Any] = {
        "name": entry.name,
        "path": entry.path,
        "kind": entry.kind,
        "size_bytes": entry.size,
        "size_human": human(entry.size),
        "percent": pct,
        "files": entry.files,
        "dirs": entry.dirs,
    }
    if entry.children:
        data["children"] = [_entry_to_dict(child, total_size) for child in entry.children]
    return data


def format_json_output(
    root_path: str,
    total_size: int,
    total_files: int,
    total_dirs: int,
    total_entries: int,
    entries: list[EntryStats],
    *,
    depth: int,
    sort_mode: str,
) -> str:
    """Serialize scan results as formatted JSON."""
    payload = {
        "path": root_path,
        "total_bytes": total_size,
        "total_human": human(total_size),
        "total_files": total_files,
        "total_dirs": total_dirs,
        "total_entries": total_entries,
        "depth": depth,
        "sort": sort_mode,
        "entries": [_entry_to_dict(e, total_size) for e in entries],
    }
    return json.dumps(payload, indent=2)


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="dirsize",
        description="du-like disk usage summarizer with proportion bars, item counts, and JSON output.",
    )
    parser.add_argument("path", nargs="?", default=".", help="target directory (default: .)")
    parser.add_argument(
        "-d",
        "--depth",
        type=int,
        default=1,
        metavar="N",
        help="directory tree depth to display (default: 1)",
    )
    parser.add_argument(
        "-n",
        "--top",
        type=int,
        default=None,
        metavar="N",
        help="show only the top N entries per level",
    )
    parser.add_argument(
        "-a",
        "--all",
        action="store_true",
        help="include dotfiles and hidden directories",
    )
    parser.add_argument(
        "--sort",
        choices=("size", "name", "count"),
        default="size",
        help="sort entries by size, name, or item count (default: size)",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="GLOB",
        help="exclude entries matching glob pattern (repeatable)",
    )
    parser.add_argument(
        "--bytes",
        action="store_true",
        help="print raw byte counts instead of human units",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit machine-readable JSON output",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors (also respects NO_COLOR)",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for dirsize."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.depth < 1:
        parser.error("--depth must be at least 1")
    if args.top is not None and args.top < 1:
        parser.error("--top must be at least 1")

    if not os.path.isdir(args.path):
        print(f"error: '{args.path}' is not a directory", file=sys.stderr)
        return 1

    total_size, total_files, total_dirs, total_entries, entries = scan_directory(
        args.path,
        depth=args.depth,
        include_all=args.all,
        excludes=args.exclude,
        sort_mode=args.sort,
        top=args.top,
    )

    if args.json:
        print(
            format_json_output(
                args.path,
                total_size,
                total_files,
                total_dirs,
                total_entries,
                entries,
                depth=args.depth,
                sort_mode=args.sort,
            )
        )
        return 0

    use_color = _should_use_color(args.no_color)
    print(
        format_human_output(
            total_size,
            total_files,
            total_dirs,
            total_entries,
            entries,
            show_bytes=args.bytes,
            use_color=use_color,
            top=args.top,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
