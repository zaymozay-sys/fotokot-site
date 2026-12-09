"""Operator-only commands. Run over SSH, never expose as a web endpoint."""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import zipfile
from pathlib import Path

def sha256_stream(stream):
    digest=hashlib.sha256()
    for block in iter(lambda: stream.read(1024*1024), b''):
        digest.update(block)
    return digest.hexdigest()

def open_store():
    root = Path(os.environ["FOTOKOT_DATA_DIR"]).resolve(strict=True)
    if not root.is_dir() or root.stat().st_mode & 0o077:
        raise RuntimeError("Private storage must have mode 0700")
    db_path = root / "orders.sqlite3"
    if not db_path.is_file():
        raise RuntimeError("No order database yet")
    db = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return root, db

def get_order(db, number):
    row = db.execute("SELECT * FROM orders WHERE number=?", (number,)).fetchone()
    if row is None:
        raise RuntimeError("Order not found")
    return row

def safe_child(root, name):
    child = root / name
    if child.is_symlink() or child.resolve().parent != root:
        raise RuntimeError("Invalid stored path")
    return child

def export_order(root, row, destination):
    target = Path(destination).expanduser().absolute()
    parent = target.parent.resolve(strict=True)
    if parent.stat().st_mode & 0o077:
        raise RuntimeError("Export directory must be private (0700)")
    if parent == root or parent.is_relative_to(root):
        raise RuntimeError("Use a separate private export directory")
    public = Path(os.environ["FOTOKOT_PUBLIC_ROOT"]).resolve(strict=True)
    if parent == public or parent.is_relative_to(public):
        raise RuntimeError("Never export to the public web directory")
    folder = safe_child(root, row["folder"])
    payload = json.loads(row["payload"])
    metadata = {"order_number":row["number"],"created_at":row["created_at"],**payload}
    archive = None
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        archive = target
        with os.fdopen(fd,"wb") as stream:
            with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_STORED) as z:
                z.writestr("order.json",json.dumps(metadata,ensure_ascii=False,indent=2))
                z.writestr("accepted-offer.html",row["offer_snapshot"])
                for item in payload["attachments"]:
                    file = safe_child(folder,item["stored_name"])
                    with file.open("rb") as source:
                        digest=sha256_stream(source)
                    if digest!=item["sha256"] or file.stat().st_size!=item["bytes"]:
                        raise RuntimeError("Original file integrity check failed")
                    z.write(file,arcname="position-"+str(item["position"])+"/"+file.name)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        if archive is not None:
            archive.unlink(missing_ok=True)
        raise
    print(f"Заказ №{row['number']}: архив подготовлен: {target}")

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description="ФотоКот: закрытая работа с заказами")
    sub=parser.add_subparsers(dest="cmd",required=True)
    listing=sub.add_parser("list")
    listing.add_argument("--limit",type=int,default=30)
    for name in ("show","export"):
        command=sub.add_parser(name)
        command.add_argument("number",type=int)
        if name=="export":
            command.add_argument("destination")
    args=parser.parse_args()
    root, db=open_store()
    try:
        if args.cmd=="list":
            for row in db.execute("SELECT number,created_at FROM orders ORDER BY number DESC LIMIT ?",(min(max(args.limit,1),200),)):
                print(f"Заказ №{row['number']}  {row['created_at']}")
        elif args.cmd=="show":
            row=get_order(db,args.number)
            print(json.dumps({"order_number":row["number"],"created_at":row["created_at"],**json.loads(row["payload"])},ensure_ascii=False,indent=2))
        else:
            export_order(root,get_order(db,args.number),args.destination)
    finally:
        db.close()

if __name__=="__main__":
    try:
        main()
    except (OSError, RuntimeError, KeyError, sqlite3.Error, ValueError) as exc:
        print("Не удалось выполнить команду: "+str(exc),file=sys.stderr)
        sys.exit(1)
