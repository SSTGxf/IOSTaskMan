import argparse
import asyncio
import json
from dataclasses import asdict
from . import __version__
from .discovery import discovery_snapshot
from .probe import probe
from .pairing import verify, TrustRequired, WrongDevice

def main():
    parser = argparse.ArgumentParser(description="IOSTaskMan wireless discovery and trust verification")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="Browse local Apple services (not proof of trust)")
    scan.add_argument("--timeout", type=float, default=4)
    identify = sub.add_parser("identify", help="Read public identity from a selected local IP")
    identify.add_argument("host")
    connect = sub.add_parser("connect", help="Verify existing Apple trust over Wi-Fi")
    connect.add_argument("host", help="Select the IP from scan output")
    connect.add_argument("--udid", help="Optional expected device identifier")
    connect.add_argument("--pair-records", help="Optional local folder of existing trusted records")
    args = parser.parse_args()
    try:
        if args.command == "scan":
            result = {"devices": [asdict(d) for d in discovery_snapshot(args.timeout)],
                      "note": "Advertisements are unverified; no device or OS identity inferred."}
        elif args.command == "identify":
            result = asyncio.run(probe(args.host))
        else:
            result = asyncio.run(verify(args.host, args.udid, args.pair_records))
        print(json.dumps(result, indent=2))
        return 0
    except TrustRequired:
        print(json.dumps({"error": "trust_required", "hint": "Use an existing Apple pairing record and ensure Wi-Fi connections are enabled. An unpaired iPhone may require one-time USB setup."}))
        return 2
    except WrongDevice:
        print(json.dumps({"error": "device_mismatch"}))
        return 3
    except (Exception, KeyboardInterrupt) as exc:
        print(json.dumps({"error": type(exc).__name__, "hint": "Check dependencies, local network and device availability."}))
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
