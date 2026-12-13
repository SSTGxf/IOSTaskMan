"""Explicit Wi-Fi-only developer session. Never use upstream USB selection."""
import asyncio
from contextlib import asynccontextmanager, AsyncExitStack
from pathlib import Path
from .discovery import normalize_address
from .pairing import TrustRequired, WrongDevice

DVT_SERVICE = "com.apple.instruments.dtservicehub"

async def _wifi_provider(host, udid, records, remote_id, remote_port):
    from pymobiledevice3.remote.userspace_tunnel import TunnelProvider
    from pymobiledevice3.remote.tunnel_service import (
        CoreDeviceTunnelProxy, create_core_device_tunnel_service_using_remotepairing,
    )
    if remote_id:
        service = await create_core_device_tunnel_service_using_remotepairing(
            remote_id, host, remote_port, autopair=False, connect_timeout=10)
        if not service.encryption_key or service.remote_identifier != remote_id:
            await service.close()
            raise TrustRequired("RemotePairing record not accepted")
        return TunnelProvider(service)
    from pymobiledevice3.lockdown import create_using_mobdev2
    from pymobiledevice3.exceptions import NotPairedError
    try:
        lockdown = await create_using_mobdev2(
            hostname=host, udid=udid,
            pair_records=Path(records).expanduser() if records else None)
    except NotPairedError as exc:
        raise TrustRequired("Existing Apple trust record required") from exc
    try:
        if not lockdown.paired:
            raise TrustRequired("Existing Apple trust record required")
        if lockdown.all_values.get("DeviceClass") not in ("iPhone", "iPad"):
            raise WrongDevice("Expected iPhone or iPad")
        if not lockdown.udid or (udid and lockdown.udid != udid):
            raise WrongDevice("Unexpected device")
        return TunnelProvider(await CoreDeviceTunnelProxy.create(lockdown), lockdown)
    except BaseException:
        await lockdown.close()
        raise

@asynccontextmanager
async def developer_session(host, udid=None, records=None, remote_id=None,
                            remote_port=49152, timeout=35):
    host = normalize_address(host)
    if not 1 <= remote_port <= 65535:
        raise ValueError("Invalid RemotePairing port")
    if remote_id and (not udid or records):
        raise ValueError("RemotePairing requires --udid and uses its own local record store")
    from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel
    from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
    expected = [udid]
    async def factory():
        provider = await _wifi_provider(host, udid, records, remote_id, remote_port)
        if provider.lockdown is not None:
            expected[0] = provider.lockdown.udid
        return provider

    handle = UserspaceRsdTunnel(provider_factory=factory, autopair=False,
                                 remotepairing_fallback=False)
    async with AsyncExitStack() as stack:
        stack.push_async_callback(handle.aclose)
        rsd = await asyncio.wait_for(handle.aopen(), timeout)
        if not expected[0] or rsd.udid != expected[0]:
            raise WrongDevice("RSD identity does not match selected phone")
        if not str(rsd.product_type).startswith(("iPhone", "iPad")):
            raise WrongDevice("Expected iPhone or iPad")
        services = (rsd.peer_info or {}).get("Services", {})
        if DVT_SERVICE not in services:
            raise RuntimeError("Instruments unavailable; check Developer Mode and developer image")
        dvt = DvtProvider(rsd)
        stack.push_async_callback(dvt.close)
        await asyncio.wait_for(dvt.connect(), 15)
        yield rsd, dvt

def session_info(rsd):
    return {"state": "developer_connected", "transport": "wifi",
            "tunnel": "userspace", "model": rsd.product_type,
            "ios_version": rsd.product_version,
            "instruments": True,
            "service_count": len((rsd.peer_info or {}).get("Services", {}))}

async def inspect_session(host, hold=0, **kwargs):
    async with developer_session(host, **kwargs) as (rsd, _):
        print_json(session_info(rsd))
        if hold:
            await asyncio.sleep(hold)

def print_json(value):
    import json
    print(json.dumps(value, allow_nan=False), flush=True)
