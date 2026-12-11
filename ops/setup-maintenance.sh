#!/bin/bash
set -euo pipefail

install -d -m 0700 /var/backups/fotokot
install -d -m 0755 /usr/local/lib/fotokot
install -m 0600 /dev/stdin /usr/local/lib/fotokot/backup-orders.py <<'PYTHON'
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tarfile
import tempfile
import time

DATA = Path("/var/lib/fotokot/data")
BACKUPS = Path("/var/backups/fotokot")
KEEP = 7


def checked_path(parent, name):
    if not name or Path(name).name != name or name in (".", ".."):
        raise ValueError("Invalid stored path")
    path = parent / name
    if path.is_symlink():
        raise ValueError("Unexpected symlink in order storage")
    return path


def backup():
    with tempfile.TemporaryDirectory(dir=BACKUPS, prefix=".work-") as directory:
        work = Path(directory)
        database = work / "orders.sqlite3"
        source = sqlite3.connect(f"{(DATA / database.name).as_uri()}?mode=ro", uri=True, timeout=30)
        snapshot = sqlite3.connect(database)
        try:
            source.backup(snapshot)
            if snapshot.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("SQLite integrity check failed")
            photos = []
            for folder, payload in snapshot.execute("SELECT folder,payload FROM orders"):
                for photo in json.loads(payload).get("attachments", []):
                    file = checked_path(checked_path(DATA, folder), photo["stored_name"])
                    photos.append((file, photo["bytes"], photo["sha256"]))
        finally:
            snapshot.close()
            source.close()

        estimate = database.stat().st_size + sum(size + 4096 for _, size, _ in photos)
        if shutil.disk_usage(BACKUPS).free < estimate + 512 * 1024**2:
            raise RuntimeError("Insufficient space for backup and 512 MiB reserve")

        temporary = work / "orders.tar.gz"
        with tarfile.open(temporary, "w:gz", compresslevel=1) as archive:
            archive.add(database, arcname=database.name, recursive=False)
            for file, size, _ in photos:
                with file.open("rb") as stream:
                    info = archive.gettarinfo(file, arcname=str(file.relative_to(DATA)), fileobj=stream)
                    if not info.isfile() or info.size != size:
                        raise ValueError("Order photo changed during backup")
                    archive.addfile(info, stream)

        with tarfile.open(temporary, "r:gz") as archive:
            with database.open("rb") as stream:
                original = hashlib.file_digest(stream, "sha256")
            with archive.extractfile(database.name) as stream:
                if hashlib.file_digest(stream, "sha256").digest() != original.digest():
                    raise RuntimeError("Archived SQLite copy failed verification")
            for file, _, expected in photos:
                with archive.extractfile(str(file.relative_to(DATA))) as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                        raise RuntimeError("Archived photo failed verification")

        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        final = BACKUPS / f"orders-{stamp}.tar.gz"
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        temporary.replace(final)
        for old in sorted(BACKUPS.glob("orders-*.tar.gz"), reverse=True)[KEEP:]:
            old.unlink()
        print(f"BACKUP_OK {final} photos={len(photos)}", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            backup()
            break
        except FileNotFoundError:
            if attempt == 2:
                raise
            time.sleep(2)
PYTHON

cat > /etc/systemd/system/fotokot-backup.service <<'UNIT'
[Unit]
Description=FotoKot orders and photo backup

[Service]
Type=oneshot
UMask=0077
ExecStart=/usr/bin/python3 /usr/local/lib/fotokot/backup-orders.py
UNIT

cat > /etc/systemd/system/fotokot-backup.timer <<'UNIT'
[Unit]
Description=Daily FotoKot backup

[Timer]
OnCalendar=*-*-* 04:15:00 Europe/Moscow
Persistent=true

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl start fotokot-backup.service
systemctl enable --now fotokot-backup.timer
journalctl -u fotokot-backup.service -n 15 --no-pager | sed -n '/BACKUP_OK/p'
systemctl list-timers fotokot-backup.timer --no-pager

nginx -t
if ! certbot plugins --non-interactive 2>&1 | grep -q '^\* nginx'; then
    if [ "$(command -v certbot)" = /usr/bin/certbot ] && dpkg -s certbot >/dev/null 2>&1; then
        apt-get install -y --no-install-recommends --no-upgrade python3-certbot-nginx
    else
        echo CERTBOT_NGINX_PLUGIN_UNAVAILABLE >&2
        exit 1
    fi
fi
certbot reconfigure --cert-name fotokotprint.ru --nginx --non-interactive
if ! systemctl is-active --quiet snap.certbot.renew.timer; then
    systemctl enable --now certbot.timer
fi
install -d -m 0755 /etc/letsencrypt/renewal-hooks/deploy
if [ ! -e /etc/letsencrypt/renewal-hooks/deploy/fotokot-nginx ]; then
    install -m 0755 /dev/stdin /etc/letsencrypt/renewal-hooks/deploy/fotokot-nginx <<'HOOK'
#!/bin/sh
nginx -t && systemctl reload nginx
HOOK
fi
systemctl list-timers '*certbot*' --no-pager
echo HTTPS_RENEWAL_OK
