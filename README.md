# dirsize

`du`-like disk usage summarizer: sizes of a directory's immediate
children, sorted largest first, human-readable units.

## Usage

```
python3 dirsize.py [path] [-n N] [--bytes]
```

`path` defaults to the current directory. `-n` limits output to the top N
entries. `--bytes` prints raw byte counts instead of human units.

## Example

```
$ python3 dirsize.py ~/Downloads -n 5
  1.2G  video-project
  340M  installers
   88M  screenshots.zip
   12M  resume-drafts
    2K  notes.txt
 total  1.6G
```

## Notes

- Symlinked directories are not followed -- a symlink into another tree
  (or a self-referencing loop) would otherwise double-count or hang.
- Permission errors on individual entries are skipped rather than aborting
  the whole scan; a `sudo`-only directory just contributes 0 rather than
  crashing the run.

## License

MIT, see `LICENSE`.
