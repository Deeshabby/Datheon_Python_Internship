# File Organizer

A Python script that tidies a cluttered folder (such as Downloads) by moving each file into a category subfolder based on its extension: Documents, Images, Videos, Audio, Archives, Code, Installers, or Others.

## Features

- Uses `os.scandir()` to find files and `shutil.move()` to move them
- Creates category folders only when they're needed
- Name collisions never overwrite: a second `report.pdf` becomes `report (1).pdf`
- Catches `PermissionError`, `FileExistsError` and other OS errors per file and keeps going
- Skips folders, hidden files, unfinished downloads (`.crdownload`, `.part`) and itself
- Prints a summary table and writes a timestamped `organizer.log`

## Usage

```bash
python organizer.py --dry-run          # preview, nothing moves
python organizer.py                    # organize your Downloads folder
python organizer.py "C:\path\to\folder"
python organizer.py --skip-unknown     # leave unrecognized types in place
```

## Example summary

```
============================================
 ORGANIZE COMPLETE
============================================
  Archives          1 file(s)
  Code              2 file(s)
  Documents         3 file(s)
  Images            2 file(s)
--------------------------------------------
  Relocated        13
  Renamed           1   (name collisions)
  Skipped           2
  Errors            0
============================================
```

Requires Python 3 (standard library only).
