import argparse
import asyncio
import json
from dataclasses import asdict
from . import __version__
from .discovery import discovery_snapshot
from .probe import probe

def main():
    parser = argparse.ArgumentParser(description="IOSTaskMan wireless device discovery")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="Browse local Apple services (not proof of trust)")
    scan.add_argument("--timeout", type=float, default=4)
    identify = sub.add_parser("identify", help="Read public identity from a selected local IP")
    identify.add_argument("host")
    args = parser.parse_args()
    try:
        if args.command == "scan":
            result = {"devices": [asdict(d) for d in discovery_snapshot(args.timeout)],
                      "note": "Advertisements are unverified; no device or OS identity inferred."}
        else:
            result = asyncio.run(probe(args.host))
        print(json.dumps(result, indent=2))
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        print(json.dumps({"error": type(exc).__name__, "hint": "Check dependencies, local network and device availability."}))
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
