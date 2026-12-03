"""Tests de la sauvegarde du Cercle RPG : cd ring && python3 -m unittest test_server"""

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["RING_DATA"] = str(Path(TMP) / "state.json")

import server  # noqa: E402

FICHE = {"Moi": {"t": ["curieux"], "p": {"TDAH": 2}, "n": "note"}}


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def setUp(self):
        Path(os.environ["RING_DATA"]).unlink(missing_ok=True)

    def call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req) as r:
                raw = r.read()
                return r.status, json.loads(raw) if raw and "json" in r.headers.get("Content-Type", "") else raw
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"null")

    def test_page_et_exemple(self):
        self.assertEqual(self.call("GET", "/")[0], 200)
        self.assertEqual(self.call("GET", "/data.example.json")[0], 200)
        self.assertEqual(self.call("GET", "/server.py")[0], 404)

    def test_cycle(self):
        self.assertEqual(self.call("GET", "/api/state"), (200, {}))
        st, r = self.call("PUT", "/api/state", {"assoc": FICHE, "data": {"persons": []}, "base": 0})
        self.assertEqual(st, 200)
        st, cur = self.call("GET", "/api/state")
        self.assertEqual(cur["assoc"], FICHE)
        self.assertEqual(cur["at"], r["at"])
        st, r2 = self.call("PUT", "/api/state", {"assoc": {**FICHE, "Julie": {"t": ["drôle"], "p": {}, "n": ""}}, "data": None, "base": r["at"]})
        self.assertEqual(st, 200)
        self.assertGreater(r2["at"], r["at"])

    def test_conflit(self):
        _, r = self.call("PUT", "/api/state", {"assoc": FICHE, "base": 0})
        st, body = self.call("PUT", "/api/state", {"assoc": FICHE, "base": r["at"] - 5})
        self.assertEqual(st, 409)
        self.assertEqual(body["current"]["assoc"], FICHE)

    def test_refuse_ecraser_par_vide(self):
        _, r = self.call("PUT", "/api/state", {"assoc": FICHE, "base": 0})
        st, _ = self.call("PUT", "/api/state", {"assoc": {}, "base": r["at"]})
        self.assertEqual(st, 409)
        st, _ = self.call("PUT", "/api/state?force=1", {"assoc": {}, "base": r["at"]})
        self.assertEqual(st, 200)

    def test_sauvegardes(self):
        at = 0
        for i in range(3):
            _, r = self.call("PUT", "/api/state", {"assoc": {"Moi": {"t": [str(i)], "p": {}, "n": ""}}, "base": at})
            at = r["at"]
        b = Path(TMP) / "backups"
        self.assertGreaterEqual(len(list(b.glob("v-*.json"))), 3)
        self.assertEqual(len(list(b.glob("jour-*.json"))), 1)

    def test_mauvais_corps(self):
        self.assertEqual(self.call("PUT", "/api/state", {"assoc": "x"})[0], 400)
        self.assertEqual(self.call("PUT", "/ailleurs", {"assoc": {}})[0], 404)


if __name__ == "__main__":
    unittest.main()
