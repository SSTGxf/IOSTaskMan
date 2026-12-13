"""Read-only Bonjour discovery. Advertisements are not authenticated identities."""
from dataclasses import dataclass
from threading import Lock
from time import sleep
import ipaddress

SERVICE_TYPES = ("_apple-mobdev2._tcp.local.", "_remotepairing._tcp.local.")
LOCKDOWN = SERVICE_TYPES[0]

@dataclass(frozen=True)
class Device:
    service: str
    instance: str
    addresses: tuple[str, ...]
    port: int

def normalize_address(value: str) -> str:
    address = ipaddress.ip_address(value.strip())
    if address.is_unspecified or address.is_multicast or address.is_loopback or address.is_global:
        raise ValueError("Use a local device IP address, not an Internet address")
    return str(address)

def discovery_snapshot(timeout: float = 4.0) -> list[Device]:
    if not 0.5 <= timeout <= 30:
        raise ValueError("Discovery timeout must be 0.5–30 seconds")
    from zeroconf import Zeroconf, ServiceBrowser, ServiceListener, IPVersion
    lock = Lock()
    found = {}

    class Listener(ServiceListener):
        def add_service(self, zc, service_type, name):
            info = zc.get_service_info(service_type, name, timeout=1000)
            if info is None:
                return
            addresses = []
            for raw in info.parsed_scoped_addresses():
                try:
                    addresses.append(normalize_address(raw))
                except ValueError:
                    continue
            if addresses:
                with lock:
                    found[(service_type, name)] = Device(service_type, name, tuple(sorted(set(addresses))), info.port)

        def update_service(self, zc, service_type, name):
            self.add_service(zc, service_type, name)

        def remove_service(self, zc, service_type, name):
            with lock:
                found.pop((service_type, name), None)

    zc = Zeroconf(ip_version=IPVersion.All)
    browsers = []
    try:
        listener = Listener()
        for service in SERVICE_TYPES:
            browsers.append(ServiceBrowser(zc, service, listener))
        sleep(timeout)
        with lock:
            return sorted(found.values(), key=lambda d: (d.service, d.instance))
    finally:
        for browser in browsers:
            browser.cancel()
        zc.close()
