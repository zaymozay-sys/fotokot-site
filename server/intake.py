"""Private intake service. Disabled until the operator configures and tests it."""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import uuid
import warnings
from pathlib import Path

from flask import Flask, request, jsonify
from PIL import Image
from pillow_heif import register_heif_opener
register_heif_opener(thumbnails=False)

MIB = 1024 * 1024
MAX_FILE = 50 * MIB
MAX_TOTAL = 200 * MIB
MAX_FILES = 100
RESERVE = 1024 * MIB
FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "HEIF": ".heic", "TIFF": ".tif", "BMP": ".bmp", "GIF": ".gif", "AVIF": ".avif"}
METHODS = {"Уточним позже", "Самовывоз в Липецке", "Курьер Яндекса", "Отправка через Яндекс", "Отправка через Ozon"}
Image.MAX_IMAGE_PIXELS = 100_000_000

app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=MAX_TOTAL+2*MIB, MAX_FORM_MEMORY_SIZE=512*1024, MAX_FORM_PARTS=120)

def config():
    if os.environ.get("FOTOKOT_INTAKE_ENABLED") != "1":
        raise RuntimeError("disabled")
    root = Path(os.environ["FOTOKOT_DATA_DIR"]).resolve(strict=True)
    public = Path(os.environ["FOTOKOT_PUBLIC_ROOT"]).resolve(strict=True)
    offer = Path(os.environ["FOTOKOT_OFFER_FILE"]).resolve(strict=True)
    if root == public or root.is_relative_to(public) or public.is_relative_to(root):
        raise RuntimeError("storage and public directory must be separate")
    if not root.is_dir() or root.stat().st_mode & 0o077:
        raise RuntimeError("private storage must have mode 0700")
    if not offer.is_relative_to(public) or not offer.is_file():
        raise RuntimeError("invalid offer path")
    scanner = os.environ.get("FOTOKOT_SCANNER", "clamdscan")
    if scanner not in ("none", "clamdscan", "clamscan") or (scanner != "none" and not shutil.which(scanner)):
        raise RuntimeError("scanner missing")
    return root, offer

def connection(root):
    db = sqlite3.connect(root / "orders.sqlite3", timeout=15)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("""CREATE TABLE IF NOT EXISTS orders (
      number INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL UNIQUE,
      created_at TEXT NOT NULL, folder TEXT NOT NULL UNIQUE, payload TEXT NOT NULL,
      offer_version TEXT NOT NULL, offer_snapshot BLOB NOT NULL, digest TEXT NOT NULL
    )""")
    db.commit()
    return db

def error(message, status):
    return jsonify(error=message), status

@app.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

@app.errorhandler(413)
def too_large(_):
    return error("Размер запроса превышает лимит", 413)

@app.get("/api/orders/status")
def status():
    try:
        root, offer = config()
        if shutil.disk_usage(root).free < RESERVE + MAX_TOTAL * 2:
            raise RuntimeError("disk")
        return jsonify(enabled=True, offer_version=hashlib.sha256(offer.read_bytes()).hexdigest())
    except (OSError, KeyError, RuntimeError):
        return jsonify(enabled=False), 503

def field(name, limit, required=False):
    value = request.form.get(name, "").strip()
    if len(value) > limit or (required and not value) or "\x00" in value:
        raise ValueError(name)
    return value

def validate_positions(raw):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 100:
        raise ValueError("positions")
    cleaned = []
    keys = ("id","name","size","modularCode","modules","qty","faces","pack","ribbon","custom","customWidth","customHeight","receive","date","comment","fileCount")
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("position")
        qty = item.get("qty")
        count = item.get("fileCount")
        if type(qty) is not int or not 1 <= qty <= 20 or type(count) is not int or not 0 <= count <= MAX_FILES:
            raise ValueError("quantity")
        if any(not isinstance(item.get(k), str) or not 1 <= len(item[k]) <= 160 for k in ("id","name","size")):
            raise ValueError("product")
        if not isinstance(item.get("comment",""), str) or len(item.get("comment","")) > 3000:
            raise ValueError("comment")
        row = {key: item[key] for key in keys if key in item}
        if len(json.dumps(row, ensure_ascii=False)) > 10000:
            raise ValueError("position size")
        cleaned.append(row)
    if sum(row["fileCount"] for row in cleaned) > MAX_FILES:
        raise ValueError("files")
    return cleaned

def save_original(upload, folder, index, remaining):
    original_name = upload.filename or ""
    if not original_name or len(original_name) > 255 or any(c in original_name for c in ("\x00", "\r", "\n", "/", "\\")):
        raise ValueError("filename")
    tmp = folder / (uuid.uuid4().hex + ".upload")
    digest = hashlib.sha256()
    size = 0
    with tmp.open("xb") as out:
        while True:
            block = upload.stream.read(MIB)
            if not block:
                break
            size += len(block)
            if size > MAX_FILE or size > remaining:
                raise OverflowError("file limit")
            if shutil.disk_usage(folder).free < RESERVE:
                raise OSError("disk reserve")
            digest.update(block)
            out.write(block)
        out.flush()
        os.fsync(out.fileno())
    if not size:
        raise ValueError("empty file")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(tmp, formats=list(FORMATS)) as image:
                kind = image.format
                if kind not in FORMATS:
                    raise ValueError("format")
                image.verify()
        except (OSError, Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
            raise ValueError("invalid image") from exc
    filename = f"photo_{index[0]+1}_{index[1]+1}" + FORMATS[kind]
    tmp.rename(folder / filename)
    return {"original_name":original_name,"stored_name":filename,"bytes":size,"sha256":digest.hexdigest(),"position":index[0]+1}

@app.post("/api/orders")
def intake():
    if request.headers.get("Origin") != os.environ.get("FOTOKOT_ORIGIN","https://fotokotprint.ru"):
        return error("Недопустимый источник запроса", 403)
    try:
        root, offer = config()
    except (OSError, KeyError, RuntimeError):
        return error("Приём заявок отключён", 503)
    if shutil.disk_usage(root).free < RESERVE + MAX_TOTAL * 2:
        return error("Недостаточно места", 507)
    stage = None
    final = None
    db = None
    committed = False
    try:
        if request.mimetype != "multipart/form-data":
            return error("Неверный формат", 400)
        token = field("request_id", 36, True)
        if str(uuid.UUID(token)) != token:
            raise ValueError("request_id")
        name = field("name", 120, True)
        email = field("email", 254, True)
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("email")
        receive = field("receive", 80, True)
        if receive not in METHODS:
            raise ValueError("receive")
        address = field("address", 500) if receive not in ("Самовывоз в Липецке","Уточним позже") else ""
        if field("offer_accepted", 4, True) != "true":
            raise ValueError("offer acceptance")
        version = field("offer_version", 64, True)
        snapshot = offer.read_bytes()
        if hashlib.sha256(snapshot).hexdigest() != version:
            return error("Редакция оферты изменилась", 409)
        positions = validate_positions(json.loads(field("positions", 300000, True)))
        expected = {f"photo_{i}_{j}" for i,p in enumerate(positions) for j in range(p["fileCount"])}
        if set(request.files) != expected or any(len(request.files.getlist(k)) != 1 for k in expected):
            raise ValueError("attachments")
        payload = {"name":name,"email":email,"phone":field("phone",40),"receive":receive,
                   "address":address,"comment":field("comment",3000),"positions":positions,
                   "offer_accepted":True,"offer_version":version,"attachments":[]}
        stage = Path(tempfile.mkdtemp(prefix=".incoming-",dir=root))
        size = 0
        for i, p in enumerate(positions):
            for j in range(p["fileCount"]):
                info = save_original(request.files[f"photo_{i}_{j}"],stage,(i,j),MAX_TOTAL-size)
                size += info["bytes"]
                payload["attachments"].append(info)
        if payload["attachments"] and os.environ.get("FOTOKOT_SCANNER", "clamdscan") != "none":
            scanner = os.environ.get("FOTOKOT_SCANNER", "clamdscan")
            args = [scanner, "--no-summary"]
            if scanner == "clamdscan":
                args.append("--fdpass")
            elif scanner == "clamscan":
                args.extend(["--recursive=yes", "--max-filesize=50M", "--max-scansize=200M", "--alert-exceeds-max=yes"])
            else:
                raise RuntimeError("invalid scanner")
            scan = subprocess.run(args + [str(stage)], capture_output=True, timeout=180, check=False)
            if scan.returncode != 0:
                raise RuntimeError("scan unavailable or unsafe file")
        canonical = json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":"))
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        db = connection(root)
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT number,digest FROM orders WHERE request_id=?",(token,)).fetchone()
        if previous:
            db.rollback()
            if previous[1] != digest:
                return error("Повторный идентификатор другой заявки", 400)
            return jsonify(order_number=previous[0])
        folder = uuid.uuid4().hex
        stamp = dt.datetime.now(dt.timezone.utc).isoformat()
        cursor = db.execute("INSERT INTO orders(request_id,created_at,folder,payload,offer_version,offer_snapshot,digest) VALUES(?,?,?,?,?,?,?)",(token,stamp,folder,canonical,version,snapshot,digest))
        number = cursor.lastrowid
        folder = f"order-{number:08d}-{folder}"
        db.execute("UPDATE orders SET folder=? WHERE number=?", (folder, number))
        summary = {"order_number": number, "created_at": stamp, **payload}
        with (stage / "order.json").open("x", encoding="utf-8") as stream:
            json.dump(summary, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        target = root / folder
        stage.rename(target)
        final = target
        stage = None
        db.commit()
        committed = True
        return jsonify(order_number=number), 201
    except (ValueError, TypeError, KeyError):
        return error("Проверьте данные и фотографии", 400)
    except OverflowError:
        return error("Превышен объём вложений", 413)
    except (RuntimeError, subprocess.TimeoutExpired):
        return error("Проверка фотографий не пройдена или недоступна", 503)
    except (OSError, sqlite3.Error):
        return error("Не удалось сохранить заявку", 503)
    finally:
        if db is not None:
            db.close()
        if stage is not None:
            shutil.rmtree(stage,ignore_errors=True)
        if final is not None and not committed:
            shutil.rmtree(final,ignore_errors=True)
