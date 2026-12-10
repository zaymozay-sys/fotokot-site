"""Offline operator tool: remove an order's active server data after retention review.

Stop intake, owner panel and notification services before using this tool.
It cannot destroy local copies, backups, mail or data retained elsewhere.
"""
import argparse
import datetime as dt
import os
import re
import shutil
import sqlite3
from pathlib import Path

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def private_root():
    root=Path(os.environ["FOTOKOT_DATA_DIR"]).resolve(strict=True)
    public=Path(os.environ["FOTOKOT_PUBLIC_ROOT"]).resolve(strict=True)
    if not root.is_dir() or root.stat().st_mode & 0o077:
        raise RuntimeError("Private storage must have mode 0700")
    if root==public or root.is_relative_to(public) or public.is_relative_to(root):
        raise RuntimeError("Private and public roots must be separate")
    if not (root/"orders.sqlite3").is_file() or (root/"orders.sqlite3").is_symlink():
        raise RuntimeError("Missing or invalid database")
    return root

def table_exists(db,name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None

def safe_folder(root,name):
    if not re.fullmatch(r"(?:order-[0-9]{8,}-)?[a-f0-9]{32}",name):
        raise RuntimeError("Invalid order folder")
    folder=root/name
    if folder.is_symlink() or folder.resolve().parent!=root:
        raise RuntimeError("Unsafe order folder")
    return folder

def purge(number):
    root=private_root()
    db=sqlite3.connect(root/"orders.sqlite3",timeout=15)
    db.row_factory=sqlite3.Row
    try:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("CREATE TABLE IF NOT EXISTS order_erasure (number INTEGER PRIMARY KEY, phase TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT)")
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        log=db.execute("SELECT phase FROM order_erasure WHERE number=?",(number,)).fetchone()
        row=db.execute("SELECT folder FROM orders WHERE number=?",(number,)).fetchone()
        if log and log["phase"]=="done":
            if row: raise RuntimeError("Unexpected restored order; review manually")
            return "already_done"
        if not row:
            raise RuntimeError("Order not found")
        if not table_exists(db,"order_state"):
            raise RuntimeError("Order has no terminal status")
        status=db.execute("SELECT state FROM order_state WHERE number=?",(number,)).fetchone()
        if not status or status["state"] not in ("Передан","Отменён"):
            raise RuntimeError("Only delivered or cancelled orders may be erased")
        folder=safe_folder(root,row["folder"])
        db.execute("INSERT OR IGNORE INTO order_erasure(number,phase,started_at) VALUES(?,'pending',?)",(number,now()))
        db.commit()
        # Idempotent after an interrupted operation. Never follow a symlink.
        if folder.exists():
            shutil.rmtree(folder)
        db.execute("BEGIN IMMEDIATE")
        for name in ("order_state","photo_purge","notification_sent"):
            if table_exists(db,name):
                db.execute("DELETE FROM "+name+" WHERE number=?",(number,))
        db.execute("DELETE FROM orders WHERE number=?",(number,))
        db.execute("UPDATE order_erasure SET phase='records_removed' WHERE number=?",(number,))
        db.commit()
        return finish(db,number)
    finally:
        db.close()

def finish(db,number):
    # Call with all services stopped. Remove stale SQLite WAL contents.
    busy,_,_=db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    if busy:
        raise RuntimeError("Database busy; keep services stopped and retry")
    db.execute("VACUUM")
    busy,_,_=db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    if busy:
        raise RuntimeError("Database busy; keep services stopped and retry")
    db.execute("UPDATE order_erasure SET phase='done',finished_at=? WHERE number=?",(now(),number))
    db.commit()
    busy,_,_=db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    if busy:
        raise RuntimeError("Final checkpoint busy; verify database before restart")
    return "done"

def resume(number):
    root=private_root()
    db=sqlite3.connect(root/"orders.sqlite3",timeout=15)
    try:
        if table_exists(db,"order_erasure"):
            row=db.execute("SELECT phase FROM order_erasure WHERE number=?",(number,)).fetchone()
            if row and row[0]=="records_removed":
                if db.execute("SELECT 1 FROM orders WHERE number=?",(number,)).fetchone():
                    raise RuntimeError("Unexpected existing order")
                return finish(db,number)
    finally:
        db.close()
    return purge(number)

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description="Удаление активных серверных данных заказа")
    parser.add_argument("number",type=int)
    parser.add_argument("--services-stopped",action="store_true")
    args=parser.parse_args()
    if args.number<1 or not args.services_stopped:
        parser.error("Stop all order services and specify --services-stopped")
    print("Проверьте отсутствие оснований для дальнейшего хранения, включая обязательные сроки.")
    print("Эта операция не удаляет внешние копии, почту, документы учёта или резервные копии.")
    if input(f"Для удаления введите УДАЛИТЬ {args.number}: ")!=f"УДАЛИТЬ {args.number}":
        raise SystemExit("Операция отменена")
    result=resume(args.number)
    print(f"Заказ №{args.number}: {result}. Проверьте остальные места хранения и оформите подтверждение уничтожения.")

if __name__=="__main__":
    main()
