"""Create a consistent SQLite backup using SQLite's online backup API."""
from __future__ import annotations
import argparse
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default=os.environ.get("DATABASE_PATH", "instance/prioritizer.sqlite3"))
    parser.add_argument("--output-dir", default="backups")
    args = parser.parse_args()
    source = Path(args.database)
    if not source.is_file():
        parser.error(f"Database does not exist: {source}")
    destination_dir = Path(args.output_dir)
    destination_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = destination_dir / f"prioritizer-{stamp}.sqlite3"
    with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
        src.backup(dst)
    print(f"Backup created: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
