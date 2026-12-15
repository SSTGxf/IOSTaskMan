import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import phone_task_manager as app

class ReceiverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.TelemetryHandler)
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()

    def post(self, data, token=app.PAIRING_TOKEN, path="/telemetry"):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request("POST", path, body=json.dumps(data).encode(),
                         headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
            response = conn.getresponse()
            response.read()
            return response.status
        finally:
            conn.close()

    def test_authenticated_sample(self):
        self.assertEqual(self.post({"device_name": "Test", "cpu_percent": 35.2}), 200)
        self.assertEqual(app.data_queue.get_nowait()["cpu_percent"], 35.2)

    def test_wrong_code(self):
        self.assertEqual(self.post({"device_name": "Test"}, token="wrong"), 401)

    def test_invalid_metrics(self):
        for sample in ({"cpu_percent": float("nan")}, {"cpu_percent": 101}, {"battery_level": True},
                       {"memory_used_gb": 9, "memory_total_gb": 8}):
            self.assertEqual(self.post(dict(sample, device_name="Test")), 400)

    def test_oversized_body(self):
        self.assertEqual(self.post({"device_name": "x" * app.MAX_BODY}), 413)

    def test_invalid_route(self):
        self.assertEqual(self.post({"device_name": "Test"}, path="/wrong"), 404)

if __name__ == "__main__":
    unittest.main()
