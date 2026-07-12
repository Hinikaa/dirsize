#!/usr/bin/env python3
"""du-like disk usage summarizer: sizes of immediate children, sorted, human units."""

import argparse
import os
import sys


def human(size):
    for unit in ("B", "K", "M", "G", "T"):
        if size < 1024:
            return f"{size:.0f}{unit}" if unit == "B" else f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}P"


def dir_size(path):
    total = 0
    for entry in os.scandir(path):
        try:
            if entry.is_symlink():
                continue  # don't follow symlinks into other trees or loops
            if entry.is_dir():
                total += dir_size(entry.path)
            else:
                total += entry.stat().st_size
        except OSError:
            continue  # permission denied, vanished mid-scan, etc -- skip, don't abort the whole scan
    return total


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sizes of a directory's immediate children, sorted largest first.")
    parser.add_argument("path", nargs="?", default=".")
    parser.add_argument("-n", type=int, default=None, help="show only the top N entries")
    parser.add_argument("--bytes", action="store_true", help="print raw byte counts instead of human units")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.path):
        print(f"error: '{args.path}' is not a directory", file=sys.stderr)
        return 1

    entries = []
    for entry in os.scandir(args.path):
        try:
            size = dir_size(entry.path) if entry.is_dir() and not entry.is_symlink() else entry.stat().st_size
        except OSError:
            continue
        entries.append((size, entry.name))

    entries.sort(reverse=True)
    if args.n:
        entries = entries[: args.n]

    for size, name in entries:
        size_str = str(size) if args.bytes else human(size)
        print(f"{size_str:>8}  {name}")

    total = sum(size for size, _ in entries)
    print(f"{'total':>8}  {human(total) if not args.bytes else total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
