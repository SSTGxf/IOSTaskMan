# IdleSysMon

Open IdleSysMon.xcodeproj in Xcode, select the target's Signing & Capabilities and your own Apple development team, connect an iPhone, enable Developer Mode if prompted, and build/run. Free development signing has a limited lifetime.

On first launch, allow Local Network access. Start the Windows receiver first and enter its displayed private IPv4 address and current pairing code. The app stores only the receiver address; the code must be entered again after disconnecting or restarting the app. The receiver generates a fresh code on each launch.

Prefer a private Tailscale connection; plain LAN HTTP is not encrypted. Do not expose port 8081 to the Internet. iOS local network permission and transport compatibility must be verified on a physical device.

Telemetry is polled every two seconds while the app is open. Only one network request is in flight at a time. CPU/RAM are device-wide estimates from Mach APIs. Per-app process lists and continuous background streaming are not supported.

The Xcode project and device telemetry remain unverified on actual iPhone hardware.
