"""Archive a supplied data directory under its existing wiki idea, with verified SHA-256 sums."""

import argparse
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from _paths import DEFAULT_CONFIG_PATH, load_paths, require_idea_directory


def file_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inventory(directory):
    files = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f"archive requires regular files and directories: {path}")
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = file_digest(path)
    if not files:
        raise ValueError(f"no data files in {directory}")
    return files


def archive(paths, idea, batch, source):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", batch):
        raise ValueError("batch ID must use lowercase letters, digits and single hyphens")
    archive_root = require_idea_directory(paths, idea, data=True)
    target = archive_root / "batches" / batch
    if target.resolve() != target:
        raise ValueError(f"archive destination must not traverse a symlink: {target}")
    source = source.resolve(strict=True)
    if not source.is_dir() or target.is_relative_to(source) or source.is_relative_to(target):
        raise ValueError("supply a source directory separate from the destination batch")
    files = inventory(source)
    manifest = {"idea": idea, "batch": batch, "sha256": files}

    def verify_existing():
        manifest_file = target / "manifest.json"
        archived = target / "files"
        if (manifest_file.is_symlink() or archived.is_symlink() or not manifest_file.is_file()
                or json.loads(manifest_file.read_text(encoding="utf-8")) != manifest
                or inventory(archived) != files):
            raise ValueError(f"existing batch differs; preserve it and choose a new batch ID: {target}")
        return "already archived", target, len(files)

    if target.exists():
        return verify_existing()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".import-") as tmp:
        staged = Path(tmp) / "batch"
        staged.mkdir()
        shutil.copytree(source, staged / "files", symlinks=True)
        if inventory(staged / "files") != files or inventory(source) != files:
            raise ValueError("file inventory changed during copy; retry with stable inputs")
        (staged / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            staged.rename(target)
        except OSError:
            if not target.exists():
                raise
            return verify_existing()
    return "archived", target, len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("idea")
    parser.add_argument("batch")
    parser.add_argument("source", type=Path, help="directory of original files for this batch")
    parser.add_argument("--paths-config", type=Path, default=DEFAULT_CONFIG_PATH)
    args = parser.parse_args()
    try:
        status, target, count = archive(load_paths(config_path=args.paths_config),
                                        args.idea, args.batch, args.source)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"error: {exc}\n")
    print(f"{status}: {count} files in {target}")


if __name__ == "__main__":
    main()
