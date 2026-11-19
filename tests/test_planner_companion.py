import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from tools.planner_companion import PlannerHandler


class PlannerCompanionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), PlannerHandler)
        cls.server.allowed_origins = frozenset({"http://my-raspi.local"})
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_allows_configured_origin_without_token(self):
        request = Request(
            f"{self.url}/health", headers={"Origin": "http://my-raspi.local"})
        with urlopen(request) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(
                response.headers["Access-Control-Allow-Origin"],
                "http://my-raspi.local")

    def test_rejects_untrusted_browser_origin(self):
        request = Request(
            f"{self.url}/health", headers={"Origin": "https://example.com"})
        with self.assertRaises(HTTPError) as raised:
            urlopen(request)
        self.assertEqual(raised.exception.code, 403)
        self.assertIsNone(
            raised.exception.headers.get("Access-Control-Allow-Origin"))
