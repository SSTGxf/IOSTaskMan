import asyncio
import sys
import types
import unittest
from unittest.mock import patch, AsyncMock

from iostaskman.pairing import verify, _verify, TrustRequired, WrongDevice

class NotPairedError(Exception):
    pass

class FakeClient:
    def __init__(self, paired=True, devmode=True):
        self.paired = paired
        self.all_values = {"DeviceClass": "iPhone", "DeviceName": "Test Phone",
                           "ProductVersion": "18.0", "UniqueDeviceID": "expected"}
        self.get_value = AsyncMock(return_value=devmode)
        self.closed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        self.closed = True

class PairingTests(unittest.IsolatedAsyncioTestCase):
    def modules(self, client=None, error=None):
        factory = AsyncMock(return_value=client, side_effect=error)
        return factory, {
            "pymobiledevice3": types.ModuleType("pymobiledevice3"),
            "pymobiledevice3.lockdown": types.SimpleNamespace(create_using_mobdev2=factory),
            "pymobiledevice3.exceptions": types.SimpleNamespace(NotPairedError=NotPairedError),
        }

    async def test_trusted_session(self):
        client = FakeClient()
        factory, modules = self.modules(client)
        with patch.dict(sys.modules, modules):
            result = await verify("192.168.1.2", "expected")
        factory.assert_awaited_once_with(hostname="192.168.1.2", udid="expected", pair_records=None)
        self.assertEqual(result["state"], "trusted_lockdown")
        self.assertTrue(result["developer_mode"])
        self.assertNotIn("UniqueDeviceID", result)
        self.assertTrue(client.closed)

    async def test_rejected_pair(self):
        factory, modules = self.modules(error=NotPairedError())
        with patch.dict(sys.modules, modules), self.assertRaises(TrustRequired):
            await verify("192.168.1.2")

    async def test_unpaired_client_closed(self):
        client = FakeClient(paired=False)
        factory, modules = self.modules(client)
        with patch.dict(sys.modules, modules), self.assertRaises(TrustRequired):
            await verify("192.168.1.2")
        self.assertTrue(client.closed)

    async def test_wrong_device(self):
        client = FakeClient()
        factory, modules = self.modules(client)
        with patch.dict(sys.modules, modules), self.assertRaises(WrongDevice):
            await verify("192.168.1.2", "other")
        self.assertTrue(client.closed)

    async def test_developer_mode_unknown(self):
        client = FakeClient()
        client.get_value.side_effect = RuntimeError("unsupported")
        factory, modules = self.modules(client)
        with patch.dict(sys.modules, modules):
            result = await verify("192.168.1.2")
        self.assertIsNone(result["developer_mode"])
        self.assertTrue(client.closed)

    async def test_developer_mode_disabled(self):
        factory, modules = self.modules(FakeClient(devmode=False))
        with patch.dict(sys.modules, modules):
            result = await verify("192.168.1.2")
        self.assertIs(result["developer_mode"], False)

    async def test_timeout(self):
        async def slow(*args):
            await asyncio.sleep(1)
        with patch("iostaskman.pairing._verify", side_effect=slow):
            with self.assertRaises(asyncio.TimeoutError):
                await verify("192.168.1.2", timeout=0.01)
