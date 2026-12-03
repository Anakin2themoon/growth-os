import http.client
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from uuid import uuid4

from growth.cloud_admin import CloudAdminHandler
from growth.server import PreviewServer, TENANT
from growth.store import Store


class CloudOperationsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.server = PreviewServer(("127.0.0.1", 0), CloudAdminHandler)
        self.addCleanup(self.server.server_close)
        self.server.store = Store(self.directory / "live.sqlite3")
        self.server.seed = None
        self.server.origin_key = "test-origin-key"
        self.server.upload_directory = self.directory / "uploads"
        self.server.upload_directory.mkdir()
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        headers.update(Origin=f"http://127.0.0.1:{self.server.server_port}")
        headers["X-Growth-Container-Key"] = self.server.origin_key
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def stage(self, payload):
        upload = uuid4().hex
        middle = len(payload) // 2
        for offset, chunk in [(0, payload[:middle]), (middle, payload[middle:])]:
            response = self.request("POST", f"/_growth/upload/{upload}/{offset}", chunk)
            self.assertEqual(response[0], 204)
        return {"X-Growth-Upload": upload}

    def test_staged_inspection_and_checkpoint_recovery(self):
        package = Path("examples/generic-demo.zip").read_bytes()
        headers = self.stage(package)
        headers["Content-Type"] = "application/zip"
        self.assertEqual(self.request("GET", "/_growth/apply", **{"X-Growth-Target": "/api/import/inspect", **headers})[0], 200)
        site = self.server.store.import_package(TENANT, package)
        self.server.store.add(TENANT, site, "actions", {"title": "checkpoint fixture"})
        status, database = self.request("GET", "/_growth/db")
        self.assertEqual(status, 200)

        self.server.store = Store(self.directory / "restored.sqlite3")
        self.assertEqual(self.request("GET", "/_growth/apply", **{"X-Growth-Target": "/_growth/db", **self.stage(database)})[0], 204)
        self.assertEqual(self.server.store.records(TENANT, site, "actions")[0]["title"], "checkpoint fixture")
        self.assertEqual(list(self.server.upload_directory.iterdir()), [])
        self.assertEqual(self.request("GET", f"/admin/{site}/not-a-tab")[0], 404)
