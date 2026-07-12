"""Run with: python3 test_dirsize.py -- exercises real files in a temp dir."""

import os
import tempfile

from dirsize import dir_size, human


def test_human_units():
    assert human(0) == "0B"
    assert human(500) == "500B"
    assert human(1536) == "1.5K"
    assert human(1024 * 1024 * 3) == "3.0M"


def test_dir_size_sums_nested_files():
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "a.txt"), "wb") as f:
            f.write(b"x" * 100)
        sub = os.path.join(tmp, "sub")
        os.mkdir(sub)
        with open(os.path.join(sub, "b.txt"), "wb") as f:
            f.write(b"y" * 200)
        assert dir_size(tmp) == 300


def test_dir_size_skips_symlinks():
    with tempfile.TemporaryDirectory() as tmp:
        real = tempfile.mkdtemp()
        with open(os.path.join(real, "big.bin"), "wb") as f:
            f.write(b"z" * 10_000)
        os.symlink(real, os.path.join(tmp, "link-to-elsewhere"))
        assert dir_size(tmp) == 0, "expected a symlinked directory to not be followed"


if __name__ == "__main__":
    test_human_units()
    test_dir_size_sums_nested_files()
    test_dir_size_skips_symlinks()
    print("ok")
