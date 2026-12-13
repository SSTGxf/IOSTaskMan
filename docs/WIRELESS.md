# IOSTaskMan Wi-Fi backend v0.4 — Live telemetry

Windows-first native developer-service backend, separate from the legacy companion app.

From the repository root on Windows (Python 3.11 or newer):

    py -3.11 -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements-wireless.txt
    .venv\Scripts\python.exe -m iostaskman scan
    .venv\Scripts\python.exe -m iostaskman identify 192.168.1.20

Replace the example address with your own phone's advertised address. Use the same trusted LAN, allow Python private-network access in Windows Firewall, and avoid guest networks with client isolation. An iPhone may need existing trust pairing and Wi-Fi connections enabled before it advertises lockdown. RemotePairing advertisements are listed separately and are not yet connectable by this backend. The identify command reads only public lockdown values where the device permits; null means unavailable. No USB fallback or pairing attempt is made.

Tests: `python -m unittest discover -s tests -v`. Physical device and Windows testing are pending.

Protocol foundation: https://github.com/doronz88/pymobiledevice3 (GPL-3.0-or-later). Review distribution/license obligations before bundling an EXE; dependencies are installed separately in this source preview.

## v0.2 — Verify Apple trust

    .venv\Scripts\python.exe -m iostaskman connect 192.168.1.20

The connect command opens a Wi-Fi Lockdown session using Apple's existing host trust records through pymobiledevice3. It reads only identity and Developer Mode status, then closes the session. It does not start an Instruments service, mount images, change Developer Mode, create a new trust record or fall back to USB. A successful trusted_lockdown result does not mean a developer tunnel is running.

Optionally specify --udid to enforce the intended device, or --pair-records PATH to use an existing local folder of Apple pairing records. Pair records contain private credentials: never upload them or commit them. If no existing trust works, initial iPhone setup may require a cable with Apple's Trust This Computer prompt and Wi-Fi connections enabled. No bypass is attempted. A null developer_mode means unsupported or unreadable, not disabled. Enable it manually in Settings > Privacy & Security if needed.

The developer tunnel is available in v0.3; connect still only verifies Lockdown trust. Windows and physical device validation are pending.

## v0.3 — Developer tunnel

    python -m iostaskman tunnel 192.168.1.20 --hold 30

Opens a Wi-Fi-only userspace tunnel and verifies RemoteXPC service discovery and DTX Instruments connectivity. Default provider attempts CoreDeviceProxy over the existing Wi-Fi Lockdown session (availability on Wi-Fi is device-dependent; introduced in iOS 17.4). For devices with a separate existing RemotePairing record:

    python -m iostaskman tunnel 192.168.1.20 --remote-id RECORD_ID --udid DEVICE_UDID --remote-port 49152

Use the actual advertised port and local record identifier. RemotePairing authenticates using the existing record and TCP/TLS PSK; no automatic trust creation. The userspace provider is selected explicitly to prevent upstream USB fallback. CoreDeviceProxy uses Apple's existing trusted service transport; do not assume equivalent end-to-end encryption without verification. The tunnel lives only in this process and closes on exit. No system TUN driver or admin privileges are intended. Developer Mode and a compatible mounted developer disk image may be required; this version does not modify either. Windows/device compatibility remains unverified. No remote services are exposed by IOSTaskMan.

## v0.4 — Live telemetry

    python -m iostaskman monitor 192.168.1.20 --interval-ms 500 --samples 20

Use the same --remote-id, --udid and --remote-port options as tunnel when using RemotePairing. Omit --samples to stream until Ctrl+C. Output is one JSON object per system CPU sample. The first CPU sample is discarded as unreliable. RAM counters are preserved as reported, and a used percentage estimate is emitted only when used/free/physical counts reconcile; byte conversion requires an explicitly reported page size. Missing or invalid values are null, never fake zeros. Battery and storage come from remote Lockdown domains, refreshed approximately every five seconds plus query time; data may be unavailable on some iOS versions. Storage capacity and data-volume available bytes are separate measurements, not a derived system-wide usage percentage. Processes are not exported in this release. A 15-second sample stall terminates the session; Ctrl+C and normal completion close the tunnel. No automatic reconnect yet.

This is a CLI backend preview; the existing Tkinter companion dashboard is unchanged. Test with the physical phone before considering this release functional. No IPA or EXE is produced.
