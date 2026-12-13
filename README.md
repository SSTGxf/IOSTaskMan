# IOSTaskMan — Wi-Fi developer backend v0.4.0

**Start here:** [Windows PowerShell installation and hardware test](WINDOWS-TEST.md).

See [wireless discovery, trust, developer tunnel and live telemetry setup](docs/WIRELESS.md). The original companion mode below remains available as a fallback.

# IOSTaskMan

Windows Task Manager, but for your iPhone — an EXE on the PC that shows your phone's live telemetry instead of the computer's.

## How it works

- **IdleSysMon** (iOS app, Swift) reads device-wide CPU load and RAM via Mach kernel APIs (`host_processor_info`, `host_statistics64`), plus battery, storage, network, and thermal state, and POSTs the telemetry as JSON to the PC every 2 seconds.
- **PhoneTaskManager** (Windows EXE, Python + Tkinter) listens on port 8081 and displays the phone's telemetry Task Manager-style: Battery, Storage, CPU, and Memory bars, plus Details and Log tabs.

## Layout

- `IdleSysMon/` — the iOS app source (Xcode project). See `IdleSysMon-README.md` for build/install steps.
- `PhoneTaskManager/phone_task_manager.py` — the PC receiver source. Build with PyInstaller into `PhoneTaskManager.exe`.

## Telemetry

The phone POSTs JSON to `http://<PC-IP>:8081/telemetry` (Tailscale `100.82.180.53` or LAN `10.0.0.233`). Fields are snake_case: `device_name`, `model`, `ios_version`, `battery_level`, `battery_state`, `storage_free_gb`, `storage_total_gb`, `network`, `timestamp`, `cpu_percent`, `memory_used_gb`, `memory_total_gb`, `thermal_state`.

## Limits

iOS sandboxes per-process stats, so the app reports device-wide CPU/RAM only — no per-app process list. The app must stay in the foreground to stream.
