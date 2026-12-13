import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from iostaskman.tunnel import developer_session, session_info, DVT_SERVICE

class TunnelTests(unittest.IsolatedAsyncioTestCase):
    async def test_remote_requires_expected_device(self):
        with self.assertRaises(ValueError):
            async with developer_session("192.168.1.2", remote_id="record"):
                self.fail("Unexpected session")

    async def test_invalid_port(self):
        with self.assertRaises(ValueError):
            async with developer_session("192.168.1.2", remote_port=0):
                self.fail("Unexpected session")

    async def test_public_ip_rejected(self):
        with self.assertRaises(ValueError):
            async with developer_session("8.8.8.8"):
                self.fail("Unexpected session")

    def test_status_no_identifier(self):
        rsd = SimpleNamespace(product_type="iPhone17,1", product_version="18.0",
                              udid="secret", peer_info={"Services": {DVT_SERVICE: {}}})
        result = session_info(rsd)
        self.assertTrue(result["instruments"])
        self.assertEqual(result["service_count"], 1)
        self.assertNotIn("udid", result)
