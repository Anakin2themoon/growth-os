import io
import sqlite3
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from growth.packages import read_package
from growth.store import Store


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.store = Store(self.path / "app.sqlite3")
        self.product = Path("examples/generic-demo.zip").read_bytes()
        self.service = Path("examples/service-demo.zip").read_bytes()

    def test_two_industries(self):
        a = self.store.import_package("one", self.product)
        b = self.store.import_package("one", self.service)
        self.assertEqual(self.store.site("one",a)["site"]["fields"][0]["key"],"material")
        self.assertEqual(self.store.site("one",b)["site"]["fields"][0]["key"],"capacity")
        self.assertIsNone(self.store.site("two",a))
        self.assertEqual(self.store.records("two",a,"inquiries"),[])
        with self.assertRaises(LookupError):
            self.store.add("two",a,"inquiries",{"company":"fixture"})

    def test_hash_and_inventory(self):
        for name in ("../bad.json", "unknown.json", "site.json"):
            buf = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(self.product)) as original, zipfile.ZipFile(buf, "w") as modified:
                for entry in original.namelist():
                    modified.writestr(entry,b"{}" if name==entry else original.read(entry))
                if name!="site.json":
                    modified.writestr(name,b"{}")
            with self.assertRaises(ValueError):
                read_package(buf.getvalue())

    def test_concurrent_idempotency_and_restore(self):
        with ThreadPoolExecutor(8) as workers:
            sites = list(workers.map(lambda _: self.store.import_package("one",self.product),range(10)))
            self.assertEqual(len(set(sites)),1)
            site = sites[0]
            keys = list(workers.map(lambda _: self.store.add("one",site,"inquiries",{"company":"fixture"},"same"),range(12)))
        self.assertEqual(set(keys),{"same"})
        self.assertEqual(len(self.store.records("one",site,"inquiries")),1)
        with self.assertRaises(ValueError):
            self.store.add("one",site,"inquiries",{"company":"changed"},"same")
        backup = self.path / "backup.sqlite3"
        self.assertEqual(self.store.backup(backup),"ok")
        self.assertEqual(Store(backup).records("one",site,"inquiries")[0]["company"],"fixture")
        with closing(sqlite3.connect(backup)) as connection:
            self.assertFalse(connection.execute("PRAGMA foreign_key_check").fetchall())


if __name__ == "__main__":
    unittest.main()
