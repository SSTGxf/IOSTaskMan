# IOSTaskMan — Wi-Fi developer backend v0.4.0

**Start here:** [Windows PowerShell installation and hardware test](WINDOWS-TEST.md).

See [wireless discovery, trust, developer tunnel and live telemetry setup](docs/WIRELESS.md). The original companion mode below remains available as a fallback.

# IOSTaskMan

Windows Task Manager-style monitoring for your own iPhone. IdleSysMon (SwiftUI, iOS 16+) collects device-wide telemetry and sends it every two seconds to PhoneTaskManager (Python/Tkinter).

## Pairing preview

1. Run `python PhoneTaskManager/phone_task_manager.py` on Windows. Allow inbound TCP 8081 on the trusted private network only.
2. Install the iOS companion using Xcode and your own signing team.
3. Open IdleSysMon. Allow Local Network access. Enter the PC IPv4 address shown by the receiver (without the port) and its generated pairing code, then tap Connect.
4. A successful telemetry response changes the phone status to Connected. Restarting the PC receiver generates a new code; pair again.

Prefer Tailscale on both devices for encrypted transport. Ordinary LAN HTTP does **not** encrypt the pairing code or telemetry: use it only on a trusted private network. Never port-forward the receiver or expose it to the Internet. The bearer code authenticates requests but is not encryption. Only private IPv4 and Tailscale-range IPv4 addresses are supported in this preview. The older unauthenticated Shortcut sender must add the same Authorization header.

## Build and tests

- Windows: Python 3 with Tkinter; optional EXE: `python -m pip install pyinstaller`, then `python -m PyInstaller --onefile --windowed --name PhoneTaskManager PhoneTaskManager/phone_task_manager.py`.
- Receiver tests: `python -m unittest discover -s PhoneTaskManager -p "test_*.py"`.
- iOS: open `IdleSysMon.xcodeproj` in Xcode, select your signing team and a physical iPhone, and build/run. Developer Mode may be required. See [iOS notes](IdleSysMon-README.md).

## Limits

CPU and RAM are device-wide estimates from Mach APIs; physical-device validation is still required. Per-app process monitoring is restricted by iOS sandboxing. The companion must remain in the foreground for continuous streaming. This pairing preview is source code, not a signed IPA or verified Windows EXE.
