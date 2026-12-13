"""Verify an existing Apple trust relationship over Wi-Fi; no new pairing or device writes."""
import asyncio
from .discovery import normalize_address
from .probe import public_identity

class TrustRequired(Exception):
    pass

class WrongDevice(Exception):
    pass

async def _developer_mode(client):
    try:
        result = await asyncio.wait_for(
            client.get_value("com.apple.security.mac.amfi", "DeveloperModeStatus"), 4)
    except Exception:
        return None
    return result if type(result) is bool else None

async def _verify(host, expected_udid=None, records=None):
    from pymobiledevice3.lockdown import create_using_mobdev2
    from pymobiledevice3.exceptions import NotPairedError
    from pathlib import Path
    try:
        client = await create_using_mobdev2(
            hostname=host, udid=expected_udid,
            pair_records=Path(records).expanduser() if records else None)
    except NotPairedError as exc:
        raise TrustRequired("Existing Apple trust record required") from exc
    async with client:
        if not client.paired:
            raise TrustRequired("Existing Apple trust record required")
        values = client.all_values
        if expected_udid and values.get("UniqueDeviceID") != expected_udid:
            raise WrongDevice("Connected device does not match requested UDID")
        if values.get("DeviceClass") not in ("iPhone", "iPad"):
            raise WrongDevice("Expected an iPhone or iPad")
        return {"state": "trusted_lockdown", "transport": "wifi", "host": host,
                **public_identity(values), "developer_mode": await _developer_mode(client),
                "developer_tunnel": "not_implemented", "telemetry": "not_implemented"}

async def verify(host, expected_udid=None, records=None, timeout=20):
    return await asyncio.wait_for(
        _verify(normalize_address(host), expected_udid, records), timeout)
