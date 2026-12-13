import argparse
import asyncio
import json
from dataclasses import asdict
from . import __version__
from .discovery import discovery_snapshot
from .probe import probe
from .pairing import verify, TrustRequired, WrongDevice
from .tunnel import inspect_session
from .telemetry import monitor

def developer_args(parser):
    parser.add_argument("host", help="Selected phone's local Wi-Fi IP")
    parser.add_argument("--udid", help="Expected Apple device identifier")
    parser.add_argument("--pair-records", help="Local folder of existing Lockdown records")
    parser.add_argument("--remote-id", help="Existing RemotePairing record identifier")
    parser.add_argument("--remote-port", type=int, default=49152)

def developer_options(args):
    return dict(udid=args.udid, records=args.pair_records,
                remote_id=args.remote_id, remote_port=args.remote_port)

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
    tunnel = sub.add_parser("tunnel", help="Open Wi-Fi developer tunnel and Instruments")
    developer_args(tunnel)
    tunnel.add_argument("--hold", type=int, choices=range(0, 3601), default=0, metavar="SECONDS")
    live = sub.add_parser("monitor", help="Stream system telemetry over Wi-Fi as JSON lines")
    developer_args(live)
    live.add_argument("--interval-ms", type=int, default=500)
    live.add_argument("--samples", type=int, default=0, help="0 streams until Ctrl+C")
    args = parser.parse_args()
    try:
        if args.command == "scan":
            result = {"devices": [asdict(d) for d in discovery_snapshot(args.timeout)],
                      "note": "Advertisements are unverified; no device or OS identity inferred."}
        elif args.command == "identify":
            result = asyncio.run(probe(args.host))
        elif args.command == "connect":
            result = asyncio.run(verify(args.host, args.udid, args.pair_records))
        elif args.command == "tunnel":
            asyncio.run(inspect_session(args.host, hold=args.hold, **developer_options(args)))
            return 0
        else:
            if not 250 <= args.interval_ms <= 5000 or args.samples < 0:
                parser.error("interval must be 250–5000 ms and samples >= 0")
            asyncio.run(monitor(args.host, args.interval_ms, args.samples, **developer_options(args)))
            return 0
        print(json.dumps(result, indent=2))
        return 0
    except TrustRequired:
        print(json.dumps({"error": "trust_required", "hint": "Use an existing Apple pairing record and ensure Wi-Fi connections are enabled. An unpaired iPhone may require one-time USB setup."}))
        return 2
    except WrongDevice:
        print(json.dumps({"error": "device_mismatch"}))
        return 3
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(json.dumps({"error": type(exc).__name__, "hint": "Check local network, trust records, Developer Mode and developer-image availability."}))
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
