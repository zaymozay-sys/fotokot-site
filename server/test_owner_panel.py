"""Use synthetic fixtures only; never access real orders."""
import hashlib
import io
import json
import os
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from werkzeug.security import generate_password_hash
from server import owner_panel as panel

class OwnerPanelTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        base=Path(self.tmp.name)
        self.root=base/"private"; self.root.mkdir(mode=0o700)
        self.public=base/"public"; self.public.mkdir()
        self.key="synthetic-test-secret-not-for-production-0123456789"
        self.env=patch.dict(os.environ,{"FOTOKOT_PANEL_ENABLED":"1","FOTOKOT_PANEL_SECRET":self.key,"FOTOKOT_PANEL_PASSWORD_HASH":generate_password_hash("test-password"),"FOTOKOT_DATA_DIR":str(self.root),"FOTOKOT_PUBLIC_ROOT":str(self.public)})
        self.env.start()
        panel.app.secret_key=self.key
        panel.app.config["TESTING"]=True
        self.client=panel.app.test_client()
        self.base="http://127.0.0.1:8765"
        self.photo=b"synthetic original bytes"
        folder=self.root/"test-folder";folder.mkdir(mode=0o700)
        self.file=folder/"photo_1_1.jpg";self.file.write_bytes(self.photo)
        payload={"name":"Synthetic <script>","email":"fixture@example.invalid","offer_accepted":True,"positions":[{"name":"Коллаж","qty":1,"size":"40×60","fileCount":1}],"attachments":[{"position":1,"stored_name":self.file.name,"original_name":"sample.jpg","sha256":hashlib.sha256(self.photo).hexdigest(),"bytes":len(self.photo)}]}
        _,db=panel.db_open()
        db.execute("INSERT INTO orders(request_id,created_at,folder,payload,offer_version,offer_snapshot,digest) VALUES(?,?,?,?,?,?,?)",("synthetic-token","2026-01-01T00:00:00+00:00",folder.name,json.dumps(payload),"test",b"test offer","test"))
        db.commit();db.close()
    def tearDown(self):
        self.env.stop();self.tmp.cleanup()
    def get(self,path):
        return self.client.get(path,base_url=self.base)
    def post(self,path,data):
        return self.client.post(path,data=data,base_url=self.base)
    def csrf(self,response):
        return re.search(rb'name="csrf" value="([^"]+)"',response.data).group(1).decode()
    def login(self):
        token=self.csrf(self.get("/login"))
        self.assertEqual(self.post("/login",{"csrf":token,"password":"test-password"}).status_code,302)
        return self.csrf(self.get("/"))
    def test_access(self):
        self.assertEqual(self.get("/").status_code,302)
        self.assertEqual(self.client.get("/",base_url="https://fotokotprint.ru").status_code,403)
        self.assertEqual(self.post("/login",{"password":"test-password"}).status_code,403)
        token=self.login()
        self.assertIn(b"&lt;script&gt;",self.get("/").data)
        self.assertEqual(self.post("/order/1/state",{"state":"Готов"}).status_code,403)
        self.assertEqual(self.post("/logout",{"csrf":token}).status_code,302)
        self.assertEqual(self.get("/order/1").status_code,302)
    def test_original_zip_and_purge(self):
        token=self.login()
        with self.get("/order/1/original/"+self.file.name) as original:
            self.assertEqual(original.data,self.photo)
        response=self.get("/order/1/download")
        self.assertEqual(response.status_code,200)
        with zipfile.ZipFile(io.BytesIO(response.data)) as z:
            self.assertEqual(z.read("position-1/"+self.file.name),self.photo)
            self.assertEqual(z.read("accepted-offer.html"),b"test offer")
        response.close()
        self.assertEqual(self.post("/order/1/purge",{"csrf":token,"confirm":"УДАЛИТЬ"}).status_code,409)
        self.assertEqual(self.post("/order/1/state",{"csrf":token,"state":"Передан"}).status_code,303)
        self.assertEqual(self.post("/order/1/purge",{"csrf":token,"confirm":"wrong"}).status_code,400)
        self.assertEqual(self.post("/order/1/purge",{"csrf":token,"confirm":"УДАЛИТЬ"}).status_code,303)
        self.assertFalse(self.file.exists())
        self.assertEqual(self.get("/order/1/original/"+self.file.name).status_code,404)
        _,db=panel.db_open()
        self.assertEqual(db.execute("SELECT phase FROM photo_purge").fetchone()[0],"done")
        self.assertEqual(json.loads(db.execute("SELECT payload FROM orders").fetchone()[0])["attachments"],[])
        db.close()
        self.assertEqual(self.get("/order/1").status_code,200)

if __name__=="__main__":
    unittest.main()
