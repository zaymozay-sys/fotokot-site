"""Integration tests using synthetic images and a simulated antivirus result."""
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from server import intake

class IntakeTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        base=Path(self.tmp.name)
        self.root=base/"private";self.root.mkdir(mode=0o700)
        self.public=base/"public";self.public.mkdir()
        self.offer=self.public/"offer.html";self.offer.write_text("Synthetic offer v1",encoding="utf-8")
        self.version=hashlib.sha256(self.offer.read_bytes()).hexdigest()
        self.env=patch.dict(os.environ,{"FOTOKOT_INTAKE_ENABLED":"1","FOTOKOT_DATA_DIR":str(self.root),"FOTOKOT_PUBLIC_ROOT":str(self.public),"FOTOKOT_OFFER_FILE":str(self.offer),"FOTOKOT_ORIGIN":"https://fotokotprint.ru","FOTOKOT_SCANNER":"clamdscan"})
        self.env.start();self.addCleanup(self.env.stop);self.addCleanup(self.tmp.cleanup)
        self.which=patch.object(intake.shutil,"which",return_value="/synthetic/clamdscan");self.which.start();self.addCleanup(self.which.stop)
        self.scanner=patch.object(intake.subprocess,"run",return_value=SimpleNamespace(returncode=0));self.scan=self.scanner.start();self.addCleanup(self.scanner.stop)
        self.disk=patch.object(intake.shutil,"disk_usage",return_value=SimpleNamespace(free=10*1024**3));self.disk.start();self.addCleanup(self.disk.stop)
        intake.app.config["TESTING"]=True
        self.client=intake.app.test_client()
        out=io.BytesIO();Image.new("RGB",(8,8),(41,92,167)).save(out,format="PNG");self.photo=out.getvalue()
    def request_data(self,counts=(1,),token=None):
        d={"request_id":token or str(uuid.uuid4()),"name":"Synthetic","email":"fixture@example.invalid","receive":"Самовывоз в Липецке","address":"Unused address","offer_accepted":"true","offer_version":self.version,"positions":json.dumps([{"id":"collage","name":"Коллаж","size":"40×60","qty":1,"fileCount":n} for n in counts])}
        for i,n in enumerate(counts):
            for j in range(n):
                d[f"photo_{i}_{j}"]=(io.BytesIO(self.photo),f"synthetic-{i}-{j}.png")
        return d
    def post(self,data,origin="https://fotokotprint.ru"):
        return self.client.post("/api/orders",data=data,content_type="multipart/form-data",headers={"Origin":origin})
    def records(self):
        db=sqlite3.connect(self.root/"orders.sqlite3");db.row_factory=sqlite3.Row
        try:return db.execute("SELECT * FROM orders ORDER BY number").fetchall()
        finally:db.close()
    def test_multi_position_and_originals(self):
        result=self.post(self.request_data((56,2)))
        self.assertEqual(result.status_code,201,result.get_json())
        self.assertEqual(result.get_json()["order_number"],1)
        row=self.records()[0];p=json.loads(row["payload"])
        self.assertEqual(len(p["attachments"]),58)
        self.assertEqual([a["position"] for a in p["attachments"]].count(1),56)
        self.assertEqual([a["position"] for a in p["attachments"]].count(2),2)
        self.assertEqual(p["address"],"")
        self.assertEqual(row["offer_snapshot"],self.offer.read_bytes())
        for a in p["attachments"]:
            self.assertEqual((self.root/row["folder"]/a["stored_name"]).read_bytes(),self.photo)
            self.assertEqual(a["sha256"],hashlib.sha256(self.photo).hexdigest())
    def test_number_and_duplicate(self):
        token=str(uuid.uuid4())
        self.assertEqual(self.post(self.request_data(token=token)).get_json()["order_number"],1)
        self.assertEqual(self.post(self.request_data(token=token)).get_json()["order_number"],1)
        self.assertEqual(self.post(self.request_data()).get_json()["order_number"],2)
        changed=self.request_data(token=token);changed["name"]="Changed"
        self.assertEqual(self.post(changed).status_code,400)
        self.assertEqual(len(self.records()),2)
    def test_reject_invalid_and_unaccepted(self):
        for mutate,expected in [
            (lambda d:d.update(offer_accepted="false"),400),
            (lambda d:d.update(offer_version="old"),409),
            (lambda d:d.update(email="invalid"),400),
            (lambda d:d.update(photo_0_0=(io.BytesIO(b"not a photo"),"fake.png")),400),
        ]:
            data=self.request_data();mutate(data)
            self.assertEqual(self.post(data).status_code,expected)
        self.assertEqual(self.post(self.request_data((101,))).status_code,400)
        self.assertFalse(any(self.root.glob(".incoming-*")))
        self.assertFalse((self.root/"orders.sqlite3").exists())
    def test_disabled_origin_disk_and_scanner(self):
        with patch.dict(os.environ,{"FOTOKOT_INTAKE_ENABLED":"0"}):
            self.assertEqual(self.post(self.request_data()).status_code,503)
        self.assertEqual(self.post(self.request_data(),origin="https://example.invalid").status_code,403)
        with patch.object(intake.shutil,"disk_usage",return_value=SimpleNamespace(free=0)):
            self.assertEqual(self.post(self.request_data()).status_code,507)
        self.scan.return_value=SimpleNamespace(returncode=1)
        self.assertEqual(self.post(self.request_data()).status_code,503)
        self.assertFalse(any(self.root.glob(".incoming-*")))
    def test_optional_scanner_and_formats(self):
        for kind, ext in (("JPEG","jpeg"),("PNG","png"),("HEIF","heic"),("WEBP","webp"),("TIFF","tiff"),("BMP","bmp"),("GIF","gif"),("AVIF","avif")):
            out=io.BytesIO()
            Image.new("RGB",(16,16),(12,34,56)).save(out,format=kind)
            original=out.getvalue()
            data=self.request_data()
            data["photo_0_0"]=(io.BytesIO(original),"fixture."+ext)
            with patch.dict(os.environ,{"FOTOKOT_SCANNER":"none"}):
                response=self.post(data)
            self.assertEqual(response.status_code,201,(kind,response.get_json()))
            row=self.records()[-1]
            item=json.loads(row["payload"])["attachments"][0]
            self.assertEqual((self.root/row["folder"]/item["stored_name"]).read_bytes(),original)
        self.scan.assert_not_called()

    def test_status_version(self):
        r=self.client.get("/api/orders/status")
        self.assertEqual(r.get_json()["offer_version"],self.version)
        self.assertEqual(r.headers["Cache-Control"],"no-store")
        self.offer.write_text("Synthetic offer v2")
        self.assertEqual(self.post(self.request_data()).status_code,409)

if __name__=="__main__":
    unittest.main()
