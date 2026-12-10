"""Send minimal new-order notifications from a private, scheduled operator process."""
import email.message
import fcntl
import os
import smtplib
import sqlite3
import ssl
from pathlib import Path

def main():
    os.umask(0o077)
    root=Path(os.environ["FOTOKOT_DATA_DIR"]).resolve(strict=True)
    if not root.is_dir() or root.stat().st_mode & 0o077:
        raise RuntimeError("Private storage must have mode 0700")
    if os.environ.get("FOTOKOT_NOTIFY_ENABLED")!="1":
        return
    host=os.environ["FOTOKOT_SMTP_HOST"]
    port=int(os.environ.get("FOTOKOT_SMTP_PORT","465"))
    username=os.environ["FOTOKOT_SMTP_USER"]
    password=os.environ["FOTOKOT_SMTP_PASSWORD"]
    recipient=os.environ["FOTOKOT_NOTIFY_TO"]
    if not (root/"orders.sqlite3").is_file():
        return
    with (root/"notify.lock").open("a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        with sqlite3.connect(root/"orders.sqlite3",timeout=15) as db:
            db.execute("CREATE TABLE IF NOT EXISTS notification_sent (number INTEGER PRIMARY KEY, sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            db.commit()
            pending=db.execute("SELECT o.number FROM orders o LEFT JOIN notification_sent n ON n.number=o.number WHERE n.number IS NULL ORDER BY o.number LIMIT 30").fetchall()
            if not pending:
                return
            with smtplib.SMTP_SSL(host,port,timeout=30,context=ssl.create_default_context()) as smtp:
                smtp.login(username,password)
                for (number,) in pending:
                    msg=email.message.EmailMessage()
                    msg["From"]=username
                    msg["To"]=recipient
                    msg["Subject"]=f"ФотоКот — Заказ №{number}"
                    msg.set_content(f"На сайте ФотоКота поступила новая заявка: Заказ №{number}.\nОткройте заказ через закрытый доступ к серверу.\n")
                    smtp.send_message(msg)
                    db.execute("INSERT OR IGNORE INTO notification_sent(number) VALUES(?)",(number,))
                    db.commit()

if __name__=="__main__":
    main()
