# IdleSysMon — iOS companion app for Phone Task Manager

Swift/SwiftUI iOS app that streams live iPhone telemetry to the **Phone Task Manager** EXE
on Seth's PC. Built from Seth's blueprint (`~/workspace/muse-learn.txt`), adapted to the
EXE's exact snake_case JSON field names.

## What it sends (every 2 seconds, HTTP POST)

- `POST http://100.82.180.53:8081/telemetry` (PC Tailscale address — tried first)
- Fallback: `POST http://10.0.0.233:8081/telemetry` (PC on home Wi-Fi)

Payload fields: `device_name`, `model`, `ios_version`, `battery_level`, `battery_state`,
`storage_free_gb`, `storage_total_gb`, `network`, `timestamp`, `cpu_percent`,
`memory_used_gb`, `memory_total_gb`, `thermal_state`.

## How the metrics are read (all device-wide — no per-process stats, iOS sandboxes those)

- **CPU**: `host_processor_info()` with `PROCESSOR_CPU_LOAD_INFO`; ticks diffed between
  polls, `% = (1 - idle/total) * 100` across all cores.
- **RAM**: `host_statistics64()` with `HOST_VM_INFO64`; used = (active + wired +
  compressed pages) × page size; total = `ProcessInfo.processInfo.physicalMemory`.
- **Battery**: `UIDevice` batteryLevel + batteryState.
- **Thermal**: `ProcessInfo.processInfo.thermalState`.
- **Storage**: `FileManager` volume `.systemFreeSize` / `.systemSize`.
- **Network**: `NWPathMonitor` — Wi-Fi / Cellular / Offline.

Dashboard: black SwiftUI screen, `isIdleTimerDisabled = true`, live CPU / RAM / battery /
thermal / storage / network cards, connection status.

## Files

- `IdleSysMon/IdleSysMonApp.swift` — app entry point.
- `IdleSysMon/ContentView.swift` — always-on dashboard, 2 s poll timer.
- `IdleSysMon/SystemMetrics.swift` — Mach kernel telemetry + battery/thermal/storage.
- `IdleSysMon/NetworkStreamer.swift` — HTTP POST streamer + network path monitor.
- `IdleSysMon/Info.plist` — includes `NSLocalNetworkUsageDescription`
  ("Streams system telemetry to local PC.") — without this iOS silently blocks LAN traffic —
  and `NSAllowsLocalNetworking` so cleartext HTTP to local IPs is allowed.
- `IdleSysMon.xcodeproj/project.pbxproj` — Xcode project (hand-written from the standard
  template; **untested — no Mac/Xcode was available to verify it**).

## STATUS — BLOCKED on the Mac being booted into macOS (2026-11-16 ~19:35 CST)

The Mac and the PC are the same physical machine, dual-boot Windows + macOS Ventura.
The PC is currently booted into **Windows** (Phone Task Manager EXE running), so macOS is
NOT running and the Mac is unreachable over SSH/Tailscale (`100.103.114.95:22` refused).
Xcode presence could therefore NOT be verified.

**Seth needs to do this:**
1. Reboot the machine into **macOS Ventura** (OpenCore boot picker).
2. Copy this whole `idlesysmon` folder to the Mac (or open it from a shared drive).
3. Open `IdleSysMon.xcodeproj` in Xcode.
   - If the project fails to open (the `.pbxproj` was hand-written and is untested):
     **fallback** — in Xcode, create a new iOS App project named `IdleSysMon`
     (SwiftUI, Swift), delete its default files, and drop in the 4 `.swift` files plus
     `Info.plist` from the `IdleSysMon/` folder. Add the two Info.plist keys by hand if
     needed: `NSLocalNetworkUsageDescription` = "Streams system telemetry to local PC."
     and `NSAppTransportSecurity` → `NSAllowsLocalNetworking` = YES.
4. In Xcode: select the IdleSysMon target → Signing & Capabilities → set **Team** to
   Seth's Apple ID (`sstg08@icloud.com`). Free Apple ID signing is fine (7-day cert,
   re-sign weekly via SideStore). **Do not enter any Apple ID password anywhere except
   Xcode's own sign-in prompt.**
5. Check Xcode is installed first (`xcodebuild -version` in Terminal). If Xcode is
   missing, that is a separate blocker — it is a large download, do not install it
   without being asked.
6. Build for a real device (not simulator): Product → Archive, then Distribute App →
   **Development** → export the `.ipa`.
   (Or: plug the iPhone in by USB and run directly from Xcode — needs Developer Mode
   on the iPhone: Settings → Privacy & Security → Developer Mode → On, then restart.)
7. Install the `.ipa` with **SideStore** (Seth already uses it): SideStore → My Apps →
   + → pick the `.ipa`. Free signing lasts 7 days; SideStore re-signs automatically
   when the phone is on the same Wi-Fi as the PC running SideStore/AltServer, or
   manually re-sign in SideStore.

## First launch

- iOS will ask for **Local Network** permission — allow it, or no packets reach the PC.
- The app must stay in the foreground to stream (iOS suspends background network for
  regular apps). Use Guided Access (Settings → Accessibility → Guided Access) to lock
  the phone to the dashboard, and/or a Shortcuts automation (Charger connected → Open
  App → IdleSysMon) to auto-launch when docked.

## Boot sequencing note

The Phone Task Manager EXE only runs while the PC is booted into **Windows**. While the
Mac side is booted into macOS to build the app, the EXE is down and cannot receive
telemetry. The loop is: boot macOS → build/export the `.ipa` → reboot to Windows →
start the EXE → install the `.ipa` on the iPhone via SideStore → open IdleSysMon on the
phone and watch the EXE's Performance tab update every 2 s.
