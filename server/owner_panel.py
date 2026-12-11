"""Owner-only browser panel, served on loopback via SSH tunnel; never proxy publicly."""
import datetime as dt
import shutil
import json
import os
import secrets
import sqlite3
import tempfile
import zipfile
import hashlib
import io
import csv
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from pathlib import Path
from flask import Flask, abort, request, redirect, url_for, session, render_template_string, send_file
from werkzeug.security import check_password_hash

register_heif_opener(thumbnails=False)
Image.MAX_IMAGE_PIXELS = 100_000_000

app = Flask(__name__)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_NAME="fotokot_owner", PERMANENT_SESSION_LIFETIME=dt.timedelta(hours=2), MAX_CONTENT_LENGTH=16*1024)
STATES=("Новый","Согласование","В производстве","Готов","Передан","Отменён")
HOSTS={"127.0.0.1:8765","localhost:8765"}
BASE="""<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Заказы · ФотоКот</title><style>
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,sans-serif;background:#f4f6fa;color:#253247}header{background:#253247;color:white;padding:17px 24px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}header a{color:white}main{max-width:1080px;margin:24px auto;padding:0 16px}h1{font-size:26px}h2{font-size:20px}a{color:#285ac0;overflow-wrap:anywhere}section{background:white;border:1px solid #dce3ee;border-radius:14px;padding:20px;margin:16px 0}button,.button{display:inline-block;border:0;border-radius:8px;background:#285ac0;color:white;padding:10px 16px;font:inherit;cursor:pointer;text-decoration:none}input,select{font:inherit;max-width:100%;padding:9px;border:1px solid #bcc8da;border-radius:7px}label{display:block;margin-bottom:7px}form{margin:10px 0}.muted{color:#64748b}.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.tablewrap{overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:520px}td,th{padding:12px 8px;text-align:left;border-bottom:1px solid #e5eaf2}dl{display:grid;grid-template-columns:minmax(100px,1fr) 3fr;gap:8px 12px}dt{color:#64748b}dd{margin:0;overflow-wrap:anywhere;white-space:pre-wrap}.danger{color:#9a271e}.photo-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:12px}.photo-card{min-width:0;background:#f4f6fa;border-radius:10px;padding:12px}.photo-card img{width:100%;height:160px;object-fit:contain;display:block;margin-bottom:8px}.photo-card strong{display:block;overflow-wrap:anywhere}li{overflow-wrap:anywhere}.error{color:#9a271e}@media(max-width:520px){section{padding:14px}dl{grid-template-columns:1fr;gap:3px}dd{margin-bottom:8px}}
:root{color-scheme:light;--ink:#172740;--muted:#52647c;--line:#dde5ef;--blue:#2456b8}
body{background:#f2f5fa;color:var(--ink)}
header{background:#14263f;padding:12px max(16px,calc((100vw - 1060px)/2));gap:16px}
header strong{font-size:17px}header form{margin:0}header button{background:#294260;padding:7px 13px}
main{max-width:1092px;margin:26px auto 48px}
h1{font-size:clamp(25px,4vw,36px);line-height:1.15;margin:0}h2{margin-top:0}
section{padding:22px;border-color:var(--line);box-shadow:0 2px 6px #18284008}
a,button,input,select{outline-offset:3px}
.page-heading{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;margin:15px 0}
.order-filter{margin:0 0 16px}.order-filter label{margin:0;font-weight:600}
.orders-list{min-width:0}.orders-list td{padding:13px 10px}.orders-list th{font-size:13px;color:var(--muted)}
.order-number{font-weight:750;text-decoration:none}.order-number:hover{text-decoration:underline}
.badge{display:inline-block;padding:4px 11px;border-radius:20px;background:#e8eef6;color:#354963;font-weight:650;font-size:13px;white-space:nowrap}
.badge[data-state="Новый"]{background:#e8efff;color:#214eaa}.badge[data-state="В производстве"]{background:#fff0d4;color:#785209}
.badge[data-state="Готов"],.badge[data-state="Передан"]{background:#e1f4e8;color:#23613b}.badge[data-state="Отменён"]{background:#fbe8e6;color:#902f28}
.order-tools{background:#f2f6fc;border-radius:10px;padding:12px;margin:12px 0 16px}.order-tools form{margin:0}.order-tools label{margin:0}
a.button{white-space:normal}.photo-card a{display:inline-block;margin-top:8px}.photo-card img{height:185px;background:#e9eef6;border-radius:8px}
@media(max-width:640px){header{padding:10px 16px}main{margin-top:17px}section{padding:14px}.orders-list,.orders-list tbody{display:block}.orders-list thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}.orders-list tr{display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--line);border-radius:11px;margin-bottom:10px;padding:9px;gap:2px;min-width:0}.orders-list td{border:0;padding:5px;min-width:0;overflow-wrap:anywhere}.orders-list td[data-label]::before{content:attr(data-label);display:block;color:var(--muted);font-size:12px}.orders-list td[colspan]{grid-column:1/-1}.orders-list .order-state{grid-row:1;grid-column:2;text-align:right}.photo-card img{height:155px}}

.position-layout{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:22px;align-items:stretch}
.position-layout.without-photos{grid-template-columns:1fr}
.position-layout dl{margin:0;grid-template-columns:minmax(110px,1fr) minmax(0,1.35fr)}
.position-photos{display:flex;flex-direction:column;min-width:0}
.position-photos h3{margin:0 0 8px}
.position-photos .photo-grid{flex:1}
.position-photos .photo-card{display:flex;flex-direction:column}
.position-photos .photo-preview{position:relative;min-height:180px;flex:1;margin-bottom:8px}
.position-photos .photo-preview img{position:absolute;inset:0;width:100%;height:100%;margin:0}
@media(max-width:700px){.position-layout{grid-template-columns:1fr;gap:16px}}
@media(max-width:520px){.position-layout dl{grid-template-columns:1fr}}
textarea{font:inherit;width:min(100%,560px);padding:9px;border:1px solid #bcc8da;border-radius:7px;display:block;margin-bottom:12px}form>input:not([type=hidden]){display:block;margin-bottom:12px}</style></head><body><header><strong>ФотоКот · Управление заказами</strong>{% if logged %}<form method="post" action="{{url_for('logout')}}"><input type="hidden" name="csrf" value="{{csrf}}"><button>Выйти</button></form>{% endif %}</header><main>BODY</main></body></html>"""

def sha256_stream(stream):
    digest=hashlib.sha256()
    for block in iter(lambda: stream.read(1024*1024), b''):
        digest.update(block)
    return digest.hexdigest()

def settings():
    if os.environ.get("FOTOKOT_PANEL_ENABLED")!="1":
        abort(503)
    key=os.environ.get("FOTOKOT_PANEL_SECRET","")
    ph=os.environ.get("FOTOKOT_PANEL_PASSWORD_HASH","")
    if len(key)<32 or not ph:
        abort(503)
    if app.secret_key != key: abort(503)
    root=Path(os.environ["FOTOKOT_DATA_DIR"]).resolve(strict=True)
    public=Path(os.environ["FOTOKOT_PUBLIC_ROOT"]).resolve(strict=True)
    if not root.is_dir() or root.stat().st_mode & 0o077 or root==public or root.is_relative_to(public) or public.is_relative_to(root):
        abort(503)
    return root, ph

# Configure secret before session decoding, and fail closed on missing configuration.
app.secret_key=os.environ.get("FOTOKOT_PANEL_SECRET") or secrets.token_hex(32)

@app.before_request
def guard():
    if request.remote_addr not in ("127.0.0.1","::1") or request.host not in HOSTS or request.headers.get("X-Forwarded-For") or request.headers.get("Forwarded"):
        abort(403)
    settings()
    if request.method=="POST":
        token=session.get("csrf","")
        if not token or not secrets.compare_digest(token,request.form.get("csrf","")):
            abort(403)
    if request.endpoint not in ("login",) and not session.get("owner"):
        return redirect(url_for("login"))

@app.after_request
def headers(response):
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Content-Security-Policy"]="default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    return response

def page(body,**kwargs):
    if not session.get("csrf"):
        session["csrf"]=secrets.token_urlsafe(32)
    return render_template_string(BASE.replace("BODY",body),logged=bool(session.get("owner")),csrf=session["csrf"],**kwargs)

@app.route("/login",methods=["GET","POST"])
def login():
    _, ph=settings()
    error=""
    if request.method=="POST":
        password=request.form.get("password","")
        if len(password)<=512 and check_password_hash(ph,password):
            session.clear()
            session["owner"]=True
            session["csrf"]=secrets.token_urlsafe(32)
            session.permanent=True
            return redirect(url_for("orders"))
        error="Неверный пароль."
    return page("""<section><h1>Вход владельца</h1><p class="muted">Закрытая панель ФотоКота</p><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label for="password">Пароль</label><input id="password" type="password" name="password" required maxlength="512" autocomplete="current-password"><p class="error">{{error}}</p><button>Войти</button></form></section>""",error=error)

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

def db_open():
    root,_=settings()
    db=sqlite3.connect(root/"orders.sqlite3",timeout=15)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS orders (
      number INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL UNIQUE,
      created_at TEXT NOT NULL, folder TEXT NOT NULL UNIQUE, payload TEXT NOT NULL,
      offer_version TEXT NOT NULL, offer_snapshot BLOB NOT NULL, digest TEXT NOT NULL
    )""")
    db.execute("CREATE TABLE IF NOT EXISTS order_state (number INTEGER PRIMARY KEY, state TEXT NOT NULL, changed_at TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS photo_purge (number INTEGER PRIMARY KEY, phase TEXT NOT NULL, file_count INTEGER NOT NULL, started_at TEXT NOT NULL, finished_at TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS order_operator (number INTEGER PRIMARY KEY, edits TEXT NOT NULL DEFAULT '{}', trashed INTEGER NOT NULL DEFAULT 0)")
    db.commit()
    return root,db

def one(db,number):
    row=db.execute("SELECT o.*,COALESCE(s.state,'Новый') AS state FROM orders o LEFT JOIN order_state s ON o.number=s.number WHERE o.number=?",(number,)).fetchone()
    if row is None: abort(404)
    return row

def matches_order(number, payload, term):
    if not term:
        return True
    number_term = term.removeprefix("№").strip()
    if number_term.isdecimal() and number_term.lstrip("0") == str(number):
        return True
    if term.casefold() in (payload.get("name") or "").casefold():
        return True
    digits = "".join(c for c in term if c.isdecimal())
    phone = "".join(c for c in (payload.get("phone") or "") if c.isdecimal())
    if len(digits) == 11 and digits[0] in "78":
        digits = digits[1:]
    return len(digits) >= 3 and all(c.isdecimal() or c in "+-() " for c in term) and digits in phone


def order_filters():
    state = request.args.get("state", "")
    return (state if state in STATES else "", request.args.get("trash") == "1",
            request.args.get("q", "").strip()[:120])


def order_rows(state, trash, term, before=None):
    _, db = db_open()
    conditions = ["COALESCE(op.trashed,0)=?"]
    args = [int(trash)]
    if state:
        conditions.append("COALESCE(s.state,'Новый')=?")
        args.append(state)
    if before and before > 0:
        conditions.append("o.number<?")
        args.append(before)
    sql = """SELECT o.number,o.created_at,o.payload,op.edits,COALESCE(s.state,'Новый') AS state
             FROM orders o LEFT JOIN order_state s ON o.number=s.number
             LEFT JOIN order_operator op ON op.number=o.number
             WHERE """ + " AND ".join(conditions) + " ORDER BY o.number DESC"
    try:
        for record in db.execute(sql, args):
            payload = json.loads(record["payload"])
            payload.update(json.loads(record["edits"] or "{}"))
            if matches_order(record["number"], payload, term):
                yield {"number": record["number"], "date": record["created_at"][:16].replace("T", " ")+" UTC",
                       "name": payload.get("name"), "email": payload.get("email"), "phone": payload.get("phone"),
                       "state": record["state"], "positions": len(payload.get("positions", [])),
                       "photos": len(payload.get("attachments", []))}
    finally:
        db.close()


def csv_cell(value):
    value = str(value if value is not None else "")
    if value[:1] in ("\t", "\r", "\n") or value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@app.get("/orders.csv")
def export_orders():
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    keys = ("number", "date", "name", "email", "phone", "state", "positions", "photos")
    writer.writerow(("Номер", "Дата", "Клиент", "Почта", "Телефон", "Статус", "Позиций", "Фото"))
    for row in order_rows(*order_filters()):
        writer.writerow(csv_cell(row[key]) for key in keys)
    return send_file(io.BytesIO(output.getvalue().encode("utf-8-sig")), mimetype="text/csv",
                     as_attachment=True, download_name="fotokot-orders.csv", conditional=False)


@app.get("/")
def orders():
    state, trash, term = order_filters()
    after = request.args.get("before", type=int)
    rows = []
    matches = order_rows(state, trash, term, after)
    try:
        for row in matches:
            rows.append(row)
            if len(rows) == 51:
                break
    finally:
        matches.close()
    next_before = rows[49]["number"] if len(rows) > 50 else None
    return page("""
<div class="page-heading"><h1>{{'Корзина заказов' if trash else 'Заказы с сайта'}}</h1><a href="{{url_for('orders') if trash else url_for('orders',trash=1)}}">{{'К заказам' if trash else 'Корзина заказов'}}</a></div>
<section aria-label="Список заказов">
<form method="get" class="row order-filter">
{% if trash %}<input type="hidden" name="trash" value="1">{% endif %}
<label for="order-search">Поиск</label><input id="order-search" name="q" value="{{term}}" maxlength="120" placeholder="Номер, имя или телефон">
<label for="state">Статус</label>
<select id="state" name="state"><option value="">Все заказы</option>
{% for item in states %}<option {% if item==state %}selected{% endif %}>{{item}}</option>{% endfor %}
</select><button>Показать</button>
{% if state or term %}<a href="{{url_for('orders',trash=1 if trash else None)}}">Сбросить</a>{% endif %}
{% if not trash and state != 'Новый' %}<a href="{{url_for('orders',state='Новый')}}">Новые</a>{% endif %}
<a href="{{url_for('export_orders',state=state,q=term,trash=1 if trash else None)}}">Скачать CSV</a>
</form>
<table class="orders-list"><thead><tr><th>Заказ</th><th>Клиент</th><th>Дата</th><th>Позиций / фото</th><th>Статус</th></tr></thead>
<tbody>{% for r in rows %}
<tr>
<td><a class="order-number" href="{{url_for('detail',number=r.number)}}">№{{r.number}}</a></td>
<td data-label="Клиент">{{r.name or '—'}}</td>
<td data-label="Дата">{{r.date}}</td>
<td data-label="Позиций / фото">{{r.positions}} / {{r.photos}}</td>
<td class="order-state"><span class="badge" data-state="{{r.state}}">{{r.state}}</span></td>
</tr>
{% else %}<tr><td colspan="5">{{'Заказы не найдены.' if state or term else 'Заказов пока нет.'}}</td></tr>{% endfor %}
</tbody></table>
{% if next_before %}<p><a href="{{url_for('orders',state=state,q=term,before=next_before,trash=1 if trash else None)}}">Более ранние заказы →</a></p>{% endif %}
</section>
""",rows=rows[:50],states=STATES,state=state,next_before=next_before,trash=trash,term=term)

@app.get("/order/<int:number>")
def detail(number):
    root,db=db_open()
    try:
        r=one(db,number); p=json.loads(r["payload"]); purge=db.execute("SELECT phase FROM photo_purge WHERE number=?",(number,)).fetchone()
        edits, trashed = operator_data(db, number)
    finally: db.close()
    p.update(edits)
    photo_sizes = {}
    if not purge:
        folder = safe_child(root, r["folder"])
        for photo in p.get("attachments", []):
            filename = photo["stored_name"]
            file = safe_child(folder, filename)
            try:
                with Image.open(file) as image:
                    width, height = image.size
                    if width * height <= Image.MAX_IMAGE_PIXELS:
                        photo_sizes[filename] = (width, height)
            except (OSError, ValueError, Image.DecompressionBombError):
                continue
    return page("""<p><a href="{{url_for('orders')}}">← Все заказы</a></p><div class="page-heading"><h1>Заказ №{{number}}</h1><span class="badge" data-state="{{state}}">{{'В корзине' if trashed else state}}</span></div><section><h2>Клиент и доставка</h2><div class="row order-tools"><a href="{{url_for('edit_order',number=number)}}">Редактировать заказ</a><a href="{{url_for('trash_order',number=number)}}">{{'Восстановить из корзины' if trashed else 'Удалить в корзину'}}</a><form method="post" action="{{url_for('change_state',number=number)}}" class="row"><input type="hidden" name="csrf" value="{{csrf}}"><label for="state">Статус</label><select name="state" id="state">{% for item in states %}<option {% if item==state %}selected{% endif %}>{{item}}</option>{% endfor %}</select><button>Сохранить статус</button></form><a class="button" href="{{url_for('download',number=number)}}">Скачать ZIP с оригиналами</a></div><dl>{% for label,key in fields %}<dt>{{label}}</dt><dd>{{p.get(key) or '—'}}</dd>{% endfor %}<dt>Создан</dt><dd>{{created}}</dd><dt>Оферта</dt><dd>{% if p.get('offer_accepted') %}Принята{% else %}Не подтверждена{% endif %}</dd></dl>{% if purge=='pending' %}<p class="danger">Удаление оригиналов не завершено. Повторите операцию.</p>{% elif purge=='done' %}<p class="muted">Оригиналы удалены из основного хранилища.</p>{% endif %}{% if (state in ('Передан','Отменён') and p.get('attachments')) or purge=='pending' %}<hr><h3>Удалить оригиналы</h3><p class="muted">Удаляйте только после завершения необходимой обработки и при отсутствии основания для дальнейшего хранения. Сведения о заказе сохраняются. Копии вне сервера удаляются отдельно.</p><form method="post" action="{{url_for('purge_photos',number=number)}}"><input type="hidden" name="csrf" value="{{csrf}}"><label>Для подтверждения введите «УДАЛИТЬ» <input name="confirm" required autocomplete="off"></label><button>Удалить оригиналы с сервера</button></form>{% endif %}</section>
{% for item in p.get('positions',[]) %}
{% set idx=loop.index %}
{% set photos=p.get('attachments',[])|selectattr('position','equalto',idx)|list %}
<section>
<h2>{{idx}}. {{item.get('name')}}</h2>
<div class="position-layout{{ ' without-photos' if not photos else '' }}">
<dl>
{% for label,key in position_fields %}
<dt>{{label}}</dt><dd>{{item.get(key) if item.get(key) not in (none, '') else '—'}}</dd>
{% endfor %}
<dt>Упаковка</dt><dd>{{'Да' if item.get('pack') else 'Нет'}}</dd>
{% if item.get('pack') and item.get('ribbon') %}<dt>Лента</dt><dd>{{item.ribbon}}</dd>{% endif %}
{% if item.get('modules') %}<dt>Модули (В × Ш, см)</dt><dd>{% for module in item.modules %}{{module|join(' × ')}}{{', ' if not loop.last else ''}}{% endfor %}</dd>{% endif %}
</dl>
{% if photos %}<div class="position-photos">
<h3>Оригиналы</h3>
<div class="photo-grid">
{% for photo in photos %}
<article class="photo-card">
{% set dimensions=photo_sizes.get(photo.stored_name) %}
{% if dimensions %}<div class="photo-preview"><img loading="lazy" decoding="async" src="{{url_for('preview',number=number,index=photo.stored_name)}}" alt="Превью фотографии"></div>{% endif %}
<strong>{{photo.original_name}}</strong>
<div>{{'%.2f'|format(photo.bytes/1048576)}} МБ · {{photo.bytes}} байт{% if dimensions %} · {{dimensions[0]}} × {{dimensions[1]}} px{% endif %}</div>
{% if not dimensions %}<p class="muted">Превью недоступно</p>{% endif %}
<a href="{{url_for('original',number=number,index=photo.stored_name)}}">Скачать оригинал</a>
</article>
{% endfor %}
</div></div>{% endif %}
</div>
{% if not photos %}<p class="muted">Нет вложений</p>{% endif %}
</section>
{% endfor %}""",number=number,p=p,state=r["state"],purge=purge["phase"] if purge else "",
                created=r["created_at"],states=STATES,photo_sizes=photo_sizes,trashed=trashed,
                fields=[("Имя","name"),("Почта","email"),("Телефон","phone"),("Получение","receive"),("Адрес","address"),("Пожелания","comment")],
                position_fields=[("Размер","size"),("Количество","qty"),("Лиц / питомцев","faces"),("Получение позиции","receive"),("Желаемая дата","date"),("Пожелания к позиции","comment"),("Композиция","modularCode")])


EDIT_FIELDS = (
    ("name", "Имя", 120), ("email", "Электронная почта", 254),
    ("phone", "Телефон", 40), ("receive", "Способ получения", 80),
    ("address", "Адрес", 500), ("comment", "Пожелания", 3000),
)

def operator_data(db, number):
    row = db.execute("SELECT edits, trashed FROM order_operator WHERE number=?", (number,)).fetchone()
    return (json.loads(row["edits"]), bool(row["trashed"])) if row else ({}, False)

@app.route("/order/<int:number>/edit", methods=["GET", "POST"])
def edit_order(number):
    _, db = db_open()
    try:
        row = one(db, number)
        if request.method == "POST":
            edits = {}
            for key, _, limit in EDIT_FIELDS:
                value = request.form.get(key, "").strip()
                if len(value) > limit or "\x00" in value or (key == "name" and not value):
                    abort(400)
                edits[key] = value
            original = json.loads(row["payload"])
            positions = []
            for index, item in enumerate(original.get("positions", []), 1):
                qty = request.form.get(f"qty_{index}", type=int)
                note = request.form.get(f"note_{index}", "").strip()
                if qty is None or not 1 <= qty <= 20 or len(note) > 3000 or "\x00" in note:
                    abort(400)
                positions.append({**item, "qty": qty, "comment": note})
            edits["positions"] = positions
            db.execute("INSERT INTO order_operator(number,edits) VALUES(?,?) ON CONFLICT(number) DO UPDATE SET edits=excluded.edits",
                       (number, json.dumps(edits, ensure_ascii=False)))
            db.commit()
            return redirect(url_for("detail", number=number), code=303)
        values = json.loads(row["payload"])
        edits, _ = operator_data(db, number)
        values.update(edits)
    finally:
        db.close()
    return page("""<h1>Редактирование заказа №{{number}}</h1><section><form method="post">
<input type="hidden" name="csrf" value="{{csrf}}">
{% for key,label,limit in fields %}
<label for="edit-{{key}}">{{label}}</label>
{% if key in ('address','comment') %}
<textarea id="edit-{{key}}" name="{{key}}" maxlength="{{limit}}" rows="3">{{values.get(key) or ''}}</textarea>
{% else %}
<input id="edit-{{key}}" name="{{key}}" value="{{values.get(key) or ''}}" maxlength="{{limit}}"
type="{{'email' if key=='email' else 'tel' if key=='phone' else 'text'}}" {% if key=='name' %}required{% endif %}>
{% endif %}
{% endfor %}
{% for item in values.get('positions', []) %}
{% set idx=loop.index %}
<fieldset><legend>{{idx}}. {{item.get('name')}}</legend>
<label>Количество <input name="qty_{{idx}}" type="number" min="1" max="20" value="{{item.get('qty')}}" required></label>
<label>Пожелания <textarea name="note_{{idx}}" maxlength="3000" rows="2">{{item.get('comment') or ''}}</textarea></label>
</fieldset>{% endfor %}
<div class="row"><button>Сохранить</button><a href="{{url_for('detail',number=number)}}">Отмена</a></div>
</form></section>""", number=number, fields=EDIT_FIELDS, values=values)

@app.route("/order/<int:number>/trash", methods=["GET", "POST"])
def trash_order(number):
    _, db = db_open()
    try:
        one(db, number)
        _, trashed = operator_data(db, number)
        if request.method == "POST":
            action = request.form.get("action")
            if action not in ("trash", "restore"):
                abort(400)
            db.execute("INSERT INTO order_operator(number,trashed) VALUES(?,?) ON CONFLICT(number) DO UPDATE SET trashed=excluded.trashed",
                       (number, int(action == "trash")))
            db.commit()
            return redirect(url_for("orders", trash=1) if action == "trash" else url_for("detail", number=number), code=303)
    finally:
        db.close()
    return page("""<h1>{{'Восстановить' if trashed else 'Удалить в корзину'}} заказ №{{number}}?</h1>
<section><form method="post" class="row"><input type="hidden" name="csrf" value="{{csrf}}">
<button name="action" value="{{'restore' if trashed else 'trash'}}">{{'Восстановить' if trashed else 'Удалить в корзину'}}</button>
<a href="{{url_for('detail',number=number)}}">Отмена</a></form></section>""", number=number, trashed=trashed)

@app.post("/order/<int:number>/state")
def change_state(number):
    state=request.form.get("state")
    if state not in STATES: abort(400)
    _,db=db_open()
    try:
        one(db,number)
        db.execute("INSERT INTO order_state(number,state,changed_at) VALUES(?,?,?) ON CONFLICT(number) DO UPDATE SET state=excluded.state, changed_at=excluded.changed_at",(number,state,dt.datetime.now(dt.timezone.utc).isoformat()))
        db.commit()
    finally: db.close()
    return redirect(url_for("detail",number=number),code=303)

@app.post("/order/<int:number>/purge")
def purge_photos(number):
    if request.form.get("confirm")!="УДАЛИТЬ": abort(400)
    root,db=db_open()
    try:
        db.execute("BEGIN IMMEDIATE")
        row=one(db,number);p=json.loads(row["payload"])
        existing=db.execute("SELECT phase FROM photo_purge WHERE number=?",(number,)).fetchone()
        if existing and existing["phase"]=="done":
            return redirect(url_for("detail",number=number),code=303)
        if not existing and row["state"] not in ("Передан","Отменён"):
            abort(409)
        attachments=p.get("attachments",[])
        if not existing and not attachments:
            abort(409)
        stamp=dt.datetime.now(dt.timezone.utc).isoformat()
        db.execute("INSERT OR IGNORE INTO photo_purge(number,phase,file_count,started_at) VALUES(?,'pending',?,?)",(number,len(attachments),stamp))
        db.commit()
        folder=safe_child(root,row["folder"])
        for item in attachments:
            name=item["stored_name"]
            path=folder/name
            if path.is_symlink() or path.resolve().parent!=folder:
                abort(409)
            path.unlink(missing_ok=True)
        p["attachments"]=[]
        for item in p.get("positions",[]): item["fileCount"]=0
        db.execute("PRAGMA secure_delete=ON")
        db.execute("UPDATE orders SET payload=? WHERE number=?",(json.dumps(p,ensure_ascii=False,separators=(",",":")),number))
        db.execute("UPDATE photo_purge SET phase='done',finished_at=? WHERE number=?",(dt.datetime.now(dt.timezone.utc).isoformat(),number))
        db.commit()
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally: db.close()
    return redirect(url_for("detail",number=number),code=303)

def safe_child(root,name):
    path=root/name
    if path.is_symlink() or path.resolve().parent!=root or not path.exists(): abort(404)
    return path

def verified(root,row,item):
    folder=safe_child(root,row["folder"])
    file=safe_child(folder,item["stored_name"])
    if not file.is_file(): abort(404)
    with file.open("rb") as stream:
        if sha256_stream(stream)!=item["sha256"] or file.stat().st_size!=item["bytes"]:
            abort(409)
    return file

@app.get("/order/<int:number>/original/<index>")
def original(number,index):
    root,db=db_open()
    try:
        row=one(db,number);p=json.loads(row["payload"])
        if db.execute("SELECT 1 FROM photo_purge WHERE number=? AND phase=\'pending\'",(number,)).fetchone(): abort(409)
    finally: db.close()
    item=next((x for x in p.get("attachments",[]) if x["stored_name"]==index),None)
    if item is None: abort(404)
    file=verified(root,row,item)
    return send_file(file,as_attachment=True,download_name=item["original_name"],mimetype="application/octet-stream",conditional=False)

@app.get("/order/<int:number>/preview/<index>")
def preview(number, index):
    root, db = db_open()
    try:
        row = one(db, number)
        if db.execute("SELECT 1 FROM photo_purge WHERE number=?",(number,)).fetchone():
            abort(404)
        item = next((photo for photo in json.loads(row["payload"]).get("attachments", [])
                     if photo["stored_name"] == index), None)
    finally:
        db.close()
    if item is None:
        abort(404)
    file = verified(root, row, item)
    output = io.BytesIO()
    try:
        with Image.open(file) as image:
            if image.width * image.height > Image.MAX_IMAGE_PIXELS:
                abort(404)
            image.thumbnail((640, 640))
            ImageOps.exif_transpose(image).convert("RGB").save(output, "JPEG", quality=82)
    except (OSError, ValueError, Image.DecompressionBombError):
        abort(404)
    output.seek(0)
    return send_file(output, mimetype="image/jpeg", conditional=False)

@app.get("/order/<int:number>/download")
def download(number):
    root,db=db_open()
    try:
        row=one(db,number);p=json.loads(row["payload"])
        if db.execute("SELECT 1 FROM photo_purge WHERE number=? AND phase=\'pending\'",(number,)).fetchone(): abort(409)
    finally: db.close()
    if shutil.disk_usage(root).free < sum(x["bytes"] for x in p.get("attachments",[]))+1024*1024*1024: abort(507)
    # Anonymous temporary file outside web root; response close releases it.
    stream=tempfile.TemporaryFile(dir=root)
    try:
        with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_STORED) as z:
            z.writestr("order.json",json.dumps({"order_number":number,"created_at":row["created_at"],**p},ensure_ascii=False,indent=2))
            z.writestr("accepted-offer.html",row["offer_snapshot"])
            for item in p.get("attachments",[]):
                file=verified(root,row,item)
                z.write(file,"position-"+str(item["position"])+"/"+file.name)
        stream.seek(0)
        response=send_file(stream,as_attachment=True,download_name=f"order-{number}.zip",mimetype="application/zip",conditional=False)
        response.call_on_close(stream.close)
        return response
    except BaseException:
        stream.close()
        raise
