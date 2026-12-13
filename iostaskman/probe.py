"""Unpaired read-only identity probe. Never creates a trust record."""
import asyncio
from .discovery import normalize_address

def public_identity(values):
    return {
        "name": values.get("DeviceName"),
        "model": values.get("ProductType"),
        "ios_version": values.get("ProductVersion"),
        "device_class": values.get("DeviceClass"),
    }

async def _probe(host):
    from pymobiledevice3.lockdown import create_using_tcp
    async with await create_using_tcp(host, autopair=False) as client:
        return public_identity(client.all_values)

async def probe(host, timeout=10):
    return await asyncio.wait_for(_probe(normalize_address(host)), timeout)
