import unittest
from unittest.mock import patch, AsyncMock
from iostaskman.discovery import normalize_address, discovery_snapshot
from iostaskman.probe import public_identity, probe

class DiscoveryTests(unittest.TestCase):
    def test_local_address(self):
        self.assertEqual(normalize_address(" 192.168.1.2 "), "192.168.1.2")
        self.assertEqual(normalize_address("fe80::1%4"), "fe80::1%4")

    def test_reject_nonlocal(self):
        for value in ("8.8.8.8", "127.0.0.1", "0.0.0.0", "224.0.0.251", "example.com"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_address(value)

    def test_timeout_validation(self):
        with self.assertRaises(ValueError):
            discovery_snapshot(0)

    def test_identity_allowlist(self):
        self.assertEqual(public_identity({"DeviceName": "Phone", "UniqueDeviceID": "private"}),
                         {"name": "Phone", "model": None, "ios_version": None, "device_class": None})

class ProbeTests(unittest.IsolatedAsyncioTestCase):
    async def test_probe_normalizes_host(self):
        with patch("iostaskman.probe._probe", new_callable=AsyncMock) as fake:
            fake.return_value = {"name": "Phone"}
            self.assertEqual(await probe(" 192.168.1.2 "), {"name": "Phone"})
            fake.assert_awaited_once_with("192.168.1.2")
