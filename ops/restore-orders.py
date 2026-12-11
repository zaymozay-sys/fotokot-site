#!/usr/bin/env python3
"""Verify and restore a FotoKot backup into a new private directory."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import tarfile
import tempfile


def restore(archive_name, destination):
    destination = destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".fotokot-restore-") as work:
        staging = Path(work) / "data"
        staging.mkdir(mode=0o700)
        files = {}
        with tarfile.open(archive_name, "r:gz") as archive:
            for member in archive:
                path = PurePosixPath(member.name)
                if (not member.isfile() or path.is_absolute() or ".." in path.parts
                        or len(path.parts) not in (1, 2) or str(path) != member.name
                        or (len(path.parts) == 1 and path.name != "orders.sqlite3")
                        or member.name in files):
                    raise ValueError(f"Unexpected archive member: {member.name}")
                target = staging.joinpath(*path.parts)
                target.parent.mkdir(mode=0o700, exist_ok=True)
                with archive.extractfile(member) as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)
                target.chmod(0o600)
                with target.open("rb") as source:
                    files[member.name] = (target.stat().st_size, hashlib.file_digest(source, "sha256").hexdigest())

        if "orders.sqlite3" not in files:
            raise ValueError("Database missing")
        database = staging / "orders.sqlite3"
        expected = set()
        with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("SQLite integrity check failed")
            rows = db.execute("SELECT folder, payload FROM orders").fetchall()
            for folder, payload in rows:
                for photo in json.loads(payload).get("attachments", []):
                    filename = f'{folder}/{photo["stored_name"]}'
                    if filename in expected or files.get(filename) != (photo["bytes"], photo["sha256"]):
                        raise ValueError("Photo missing or failed checksum")
                    expected.add(filename)
        if set(files) != expected | {"orders.sqlite3"}:
            raise ValueError("Archive contains unreferenced files")
        # Reserve the new destination atomically before making any data visible there.
        destination.mkdir(mode=0o700)
        try:
            staging.replace(destination)
        except OSError:
            destination.rmdir()
            raise
        return len(rows), len(expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("new_directory", type=Path)
    args = parser.parse_args()
    orders, photos = restore(args.archive, args.new_directory)
    print(f"RESTORE_OK orders={orders} photos={photos}")
