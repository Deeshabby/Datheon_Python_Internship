#!/usr/bin/env python3
"""
organizer.py - Tidy a cluttered folder (e.g. Downloads) by file type.

Each file in the target folder is moved into a category subfolder
(Documents, Images, Videos, Audio, Archives, Code, ...) based on its
extension. Name collisions are resolved by renaming ("report (1).pdf"),
permission problems are caught and reported, and every action is logged.

Usage:
    python organizer.py                     # organize ~/Downloads
    python organizer.py "C:/Users/me/Desktop"
    python organizer.py ~/Downloads --dry-run   # preview only, nothing moves
    python organizer.py ~/Downloads --skip-unknown
"""

import argparse
import logging
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

# ---------------------------------------------------------------------------
# Extension -> category mapping
# ---------------------------------------------------------------------------
CATEGORIES = {
    "Documents": [".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".xls", ".xlsx",
                  ".csv", ".ppt", ".pptx", ".md", ".epub"],
    "Images":    [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg", ".webp",
                  ".heic", ".tiff", ".ico"],
    "Videos":    [".mp4", ".mkv", ".mov", ".avi", ".wmv", ".flv", ".webm", ".m4v"],
    "Audio":     [".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a"],
    "Archives":  [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"],
    "Code":      [".py", ".js", ".ts", ".html", ".css", ".java", ".c", ".cpp", ".h",
                  ".cs", ".go", ".rs", ".php", ".rb", ".sh", ".json", ".xml",
                  ".yml", ".yaml", ".sql", ".ipynb"],
    "Installers": [".exe", ".msi", ".dmg", ".pkg", ".deb", ".apk"],
}

# Flattened lookup: {'.pdf': 'Documents', '.jpg': 'Images', ...}
EXTENSION_MAP = {ext: folder for folder, exts in CATEGORIES.items() for ext in exts}
OTHER_FOLDER = "Others"

# Browser downloads still in progress - never move these
PARTIAL_DOWNLOADS = {".crdownload", ".part", ".partial", ".tmp", ".download"}

log = logging.getLogger("organizer")


# ---------------------------------------------------------------------------
def setup_logging(log_file):
    log.setLevel(logging.INFO)
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(console)
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s"))
        log.addHandler(file_handler)


def category_for(path):
    """Return the category folder name for a file, or None to leave it alone."""
    return EXTENSION_MAP.get(path.suffix.lower())


def unique_destination(dest):
    """If dest exists, return 'name (1).ext', 'name (2).ext', ... instead."""
    if not dest.exists():
        return dest
    stem, suffix, parent = dest.stem, dest.suffix, dest.parent
    counter = 1
    while True:
        candidate = parent / f"{stem} ({counter}){suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def organize(target, dry_run=False, skip_unknown=False):
    """Organize files directly inside `target`. Returns a stats dict."""
    stats = {"moved": 0, "renamed": 0, "skipped": 0, "errors": 0,
             "per_folder": Counter()}
    this_script = Path(__file__).resolve()

    with os.scandir(target) as entries:
        # Materialize the list first: we're about to change the folder's contents
        entries = sorted(entries, key=lambda e: e.name.lower())

    for entry in entries:
        path = Path(entry.path)

        # Leave folders (including our own category folders) where they are
        try:
            if not entry.is_file(follow_symlinks=False):
                continue
        except OSError:
            continue

        if (entry.name.startswith(".")            # hidden files (.DS_Store etc.)
                or path.resolve() == this_script  # don't move this script
                or path.suffix.lower() in PARTIAL_DOWNLOADS):
            log.info(f"  skip    {entry.name}")
            stats["skipped"] += 1
            continue

        folder = category_for(path)
        if folder is None:
            if skip_unknown:
                log.info(f"  skip    {entry.name}  (unknown type)")
                stats["skipped"] += 1
                continue
            folder = OTHER_FOLDER

        dest_dir = target / folder
        dest = unique_destination(dest_dir / entry.name)
        renamed = dest.name != entry.name
        note = f"  (renamed to {dest.name})" if renamed else ""

        if dry_run:
            log.info(f"  would   {entry.name}  ->  {folder}/{note}")
            stats["moved"] += 1
            stats["renamed"] += renamed
            stats["per_folder"][folder] += 1
            continue

        try:
            dest_dir.mkdir(exist_ok=True)
            if dest.exists():  # appeared since we checked (another process)
                raise FileExistsError(dest)
            shutil.move(str(path), str(dest))
            log.info(f"  moved   {entry.name}  ->  {folder}/{note}")
            stats["moved"] += 1
            stats["renamed"] += renamed
            stats["per_folder"][folder] += 1
        except FileExistsError:
            log.warning(f"  EXISTS  {entry.name}: {folder}/{dest.name} already exists, left in place")
            stats["errors"] += 1
        except PermissionError:
            log.warning(f"  DENIED  {entry.name}: permission denied (file open or protected?)")
            stats["errors"] += 1
        except OSError as exc:
            log.error(f"  ERROR   {entry.name}: {exc}")
            stats["errors"] += 1

    return stats


def print_summary(stats, target, dry_run):
    title = "DRY RUN - nothing was moved" if dry_run else "ORGANIZE COMPLETE"
    line = "=" * 44
    log.info(f"\n{line}\n {title}\n {target}\n{line}")
    if stats["per_folder"]:
        for folder, count in sorted(stats["per_folder"].items()):
            log.info(f"  {folder:<14}{count:>5} file(s)")
        log.info("-" * 44)
    verb = "To relocate" if dry_run else "Relocated"
    log.info(f"  {verb:<14}{stats['moved']:>5}")
    log.info(f"  {'Renamed':<14}{stats['renamed']:>5}   (name collisions)")
    log.info(f"  {'Skipped':<14}{stats['skipped']:>5}")
    log.info(f"  {'Errors':<14}{stats['errors']:>5}")
    log.info(line)


# ---------------------------------------------------------------------------
def main(argv=None):
    parser = argparse.ArgumentParser(description="Organize a folder's files by type.")
    parser.add_argument("folder", nargs="?", default=str(Path.home() / "Downloads"),
                        help="folder to organize (default: your Downloads folder)")
    parser.add_argument("--dry-run", action="store_true",
                        help="show what would happen without moving anything")
    parser.add_argument("--skip-unknown", action="store_true",
                        help=f"leave unrecognized file types in place instead of '{OTHER_FOLDER}'")
    parser.add_argument("--log", default="organizer.log",
                        help="log file path (use '' to disable). Default: organizer.log")
    args = parser.parse_args(argv)

    setup_logging(args.log)
    target = Path(args.folder).expanduser().resolve()

    if not target.is_dir():
        log.error(f"Not a folder: {target}")
        return 1

    log.info(f"Organizing {target}{' (dry run)' if args.dry_run else ''}\n")
    try:
        stats = organize(target, dry_run=args.dry_run, skip_unknown=args.skip_unknown)
    except PermissionError:
        log.error(f"Permission denied reading {target}")
        return 1

    print_summary(stats, target, args.dry_run)
    return 1 if stats["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
