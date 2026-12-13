"""Live system-only telemetry from Apple Instruments and remote Lockdown."""
import asyncio
from contextlib import suppress
from dataclasses import asdict
from datetime import datetime, timezone
import math
import time
from .tunnel import developer_session, print_json

VM_FIELDS = ("vmFreeCount", "vmUsedCount", "vmActiveCount", "vmInactiveCount",
             "vmWireCount", "vmCompressorPageCount", "physMemSize")

def number(value, maximum=None):
    if type(value) not in (float, int) or value < 0:
        return None
    if maximum is not None and value > maximum:
        return None
    try:
        return value if math.isfinite(value) else None
    except OverflowError:
        return None

def count(value):
    value = number(value, 2**63 - 1)
    return int(value) if value is not None and value == int(value) else None

def decode_system(row, attributes_cls):
    try:
        values = asdict(attributes_cls(*row["System"]))
    except (KeyError, TypeError, ValueError):
        return {}
    return {name: count(values.get(name)) for name in VM_FIELDS}

def memory_metrics(values, page_size=None):
    used, free, total = (values.get(k) for k in ("vmUsedCount", "vmFreeCount", "physMemSize"))
    # The reported physMemSize unit is not guaranteed on every OS. Use a
    # ratio only where the reported counts reconcile; never invent byte totals.
    coherent = (used is not None and free is not None and total is not None
                and total > 0 and used + free == total)
    pct = 100.0 * used / total if coherent else None
    bytes_known = coherent and page_size in (4096, 16384, 65536)
    return {"memory_used_percent_estimate": pct,
            "memory_used_bytes": used * page_size if bytes_known else None,
            "memory_total_bytes": total * page_size if bytes_known else None,
            "memory_page_size_bytes": page_size,
            "memory_counters": values}

def normalize_power_storage(battery, disk):
    battery = battery if isinstance(battery, dict) else {}
    disk = disk if isinstance(disk, dict) else {}
    total = count(disk.get("TotalDiskCapacity"))
    free = count(disk.get("TotalDataAvailable"))
    data_total = count(disk.get("TotalDataCapacity"))
    if total == 0:
        total = None
    if data_total == 0:
        data_total = None
    if free is not None and ((total is not None and free > total) or
                             (data_total is not None and free > data_total)):
        free = None
    charging = battery.get("BatteryIsCharging")
    return {"battery_percent": number(battery.get("BatteryCurrentCapacity"), 100),
            "battery_charging": charging if type(charging) is bool else None,
            "storage_total_bytes": total,
            "storage_data_capacity_bytes": data_total,
            "storage_data_available_bytes": free}

async def _read_domain(rsd, domain):
    try:
        return await asyncio.wait_for(rsd.get_value(domain=domain), 3)
    except Exception:
        return None

async def _refresh_static(rsd, shared):
    while True:
        battery = await _read_domain(rsd, "com.apple.mobile.battery")
        disk = await _read_domain(rsd, "com.apple.disk_usage")
        shared["metrics"] = normalize_power_storage(battery, disk)
        shared["updated"] = time.monotonic()
        await asyncio.sleep(5)

class SampleDecoder:
    def __init__(self, attributes_cls, interval_ms, page_size=None):
        self.attributes_cls = attributes_cls
        self.interval_ms = interval_ms
        self.page_size = page_size
        self.cpu_seen = False
        self.system = {}
        self.system_at = None

    def ingest(self, row, now):
        if not isinstance(row, dict):
            return None
        if "System" in row:
            self.system = decode_system(row, self.attributes_cls)
            self.system_at = now if self.system else None
        usage = row.get("SystemCPUUsage")
        if not isinstance(usage, dict):
            return None
        if not self.cpu_seen:
            self.cpu_seen = True
            return None
        recent = self.system_at is not None and now - self.system_at <= max(2, 3 * self.interval_ms / 1000)
        return {"cpu_percent": number(usage.get("CPU_TotalLoad"), 100),
                "cpu_count": count(row.get("CPUCount")),
                "enabled_cpu_count": count(row.get("EnabledCPUs")),
                **memory_metrics(self.system if recent else {}, self.page_size)}

async def stream_samples(rsd, dvt, interval_ms=500, samples=0):
    from pymobiledevice3.services.dvt.instruments.sysmontap import Sysmontap
    from pymobiledevice3.services.dvt.instruments.device_info import DeviceInfo
    if not 250 <= interval_ms <= 5000 or samples < 0:
        raise ValueError("Invalid sample settings")
    page_size = None
    try:
        async with DeviceInfo(dvt) as info:
            hardware = await asyncio.wait_for(info.hardware_information(), 5)
            if isinstance(hardware, dict):
                # Only accept an explicitly named page-size field, never infer it from model.
                page_size = count(hardware.get("pageSize"))
                if page_size not in (4096, 16384, 65536):
                    page_size = None
            attrs = await asyncio.wait_for(info.sysmon_system_attributes(), 5)
    except Exception:
        # Cannot configure system-only capture without the negotiated attribute schema.
        raise
    # Avoid collecting process data in v0.4: v0.5 will opt in separately.
    tap = Sysmontap(dvt, [], list(attrs), interval_ms=interval_ms)
    decoder = SampleDecoder(tap.system_attributes_cls, interval_ms, page_size)
    static = {"metrics": normalize_power_storage(None, None), "updated": None}
    refresh = asyncio.create_task(_refresh_static(rsd, static))
    try:
        await asyncio.wait_for(tap.__aenter__(), 15)
        try:
            rows = tap.__aiter__()
            emitted = 0
            deadline = time.monotonic() + 15
            while not samples or emitted < samples:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("No system CPU sample received")
                row = await asyncio.wait_for(anext(rows), remaining)
                now = time.monotonic()
                result = decoder.ingest(row, now)
                if result is None:
                    continue
                age = None if static["updated"] is None else now - static["updated"]
                diagnostics = static["metrics"] if age is not None and age < 15 else normalize_power_storage(None, None)
                yield {"type": "telemetry", "timestamp": datetime.now(timezone.utc).isoformat(),
                       "source": "apple_instruments_wifi", **result, **diagnostics,
                       "diagnostics_age_seconds": round(max(0, age), 2) if age is not None else None}
                emitted += 1
                deadline = time.monotonic() + 15
        finally:
            await asyncio.wait_for(tap.__aexit__(None, None, None), 5)
    finally:
        refresh.cancel()
        with suppress(asyncio.CancelledError):
            await refresh

async def monitor(host, interval_ms=500, samples=0, **kwargs):
    async with developer_session(host, **kwargs) as (rsd, dvt):
        async for sample in stream_samples(rsd, dvt, interval_ms, samples):
            print_json(sample)
