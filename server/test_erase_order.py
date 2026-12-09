"""Synthetic tests for offline erasure; no real personal data."""
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from server import erase_order

class ErasureTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name)
        self.root=base/"private";self.root.mkdir(mode=0o700)
        public=base/"public";public.mkdir()
        self.env=patch.dict(os.environ,{"FOTOKOT_DATA_DIR":str(self.root),"FOTOKOT_PUBLIC_ROOT":str(public)})
        self.env.start();self.addCleanup(self.env.stop)
        self.folder=self.root/("a"*32);self.folder.mkdir()
        (self.folder/"photo_1_1.jpg").write_bytes(b"synthetic bytes")
        self.dbfile=self.root/"orders.sqlite3"
        with sqlite3.connect(self.dbfile) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE orders(number INTEGER PRIMARY KEY AUTOINCREMENT,folder TEXT,payload TEXT)")
            db.execute("CREATE TABLE order_state(number INTEGER PRIMARY KEY,state TEXT)")
            db.execute("CREATE TABLE photo_purge(number INTEGER PRIMARY KEY)")
            db.execute("CREATE TABLE notification_sent(number INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO orders(folder,payload) VALUES(?,?)",(self.folder.name,"synthetic fixture"))
            db.execute("INSERT INTO order_state VALUES(1,'Новый')")
            db.execute("INSERT INTO photo_purge VALUES(1)")
            db.execute("INSERT INTO notification_sent VALUES(1)")
    def terminal(self):
        with sqlite3.connect(self.dbfile) as db:
            db.execute("UPDATE order_state SET state='Передан' WHERE number=1")
    def test_active_rejected(self):
        with self.assertRaises(RuntimeError): erase_order.resume(1)
        self.assertTrue(self.folder.exists())
        with sqlite3.connect(self.dbfile) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM orders").fetchone()[0],1)
    def test_erase_and_sequence(self):
        self.terminal()
        self.assertEqual(erase_order.resume(1),"done")
        self.assertFalse(self.folder.exists())
        self.assertEqual(erase_order.resume(1),"already_done")
        with sqlite3.connect(self.dbfile) as db:
            for table in ("orders","order_state","photo_purge","notification_sent"):
                self.assertEqual(db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)
            self.assertEqual(db.execute("SELECT phase FROM order_erasure").fetchone()[0],"done")
            self.assertEqual(db.execute("INSERT INTO orders(folder,payload) VALUES('next','fixture')").lastrowid,2)
    def test_resume_after_interruption(self):
        self.terminal()
        with patch.object(erase_order,"finish",side_effect=RuntimeError("simulated interrupted checkpoint")):
            with self.assertRaises(RuntimeError): erase_order.resume(1)
        self.assertEqual(erase_order.resume(1),"done")
        self.assertFalse(self.folder.exists())
    def test_unsafe_path_rejected(self):
        self.terminal()
        with sqlite3.connect(self.dbfile) as db:
            db.execute("UPDATE orders SET folder='../public' WHERE number=1")
        with self.assertRaises(RuntimeError): erase_order.resume(1)
        self.assertTrue(self.folder.exists())

if __name__=="__main__":
    unittest.main()
