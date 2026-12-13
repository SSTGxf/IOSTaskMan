# Windows Wi-Fi hardware test (v0.4.0)

## Before starting

- Install Git and Python 3.11 on Windows.
- Connect your iPhone and PC to the same trusted Wi-Fi/LAN. Unlock the phone.
- On iPhone, open Settings > Wi-Fi > ⓘ beside your network and note its IPv4 address.
- Enable Developer Mode in Settings > Privacy & Security if available. An existing Apple trust record and wireless connectivity are required; initial setup may need one USB connection. A compatible developer disk image may also be required.

## 1. Download and prepare

Open PowerShell. If you already have a clone, open PowerShell in that folder and run `git pull --ff-only` instead of cloning.

```powershell
Set-Location "$HOME"
git clone https://github.com/SSTGxf/IOSTaskMan.git
Set-Location IOSTaskMan
```

From the repository root:

```powershell
py -3.11 -m venv .venv
$Python = ".\.venv\Scripts\python.exe"
& $Python -m pip install -r requirements-wireless.txt
& $Python -m iostaskman --version
& $Python -m unittest discover -s tests -v
```

Stop if installation or tests fail.

## 2. Discovery and identity (v0.1)

```powershell
$PhoneIP = Read-Host "Enter your iPhone IPv4 address"
Test-NetConnection $PhoneIP -Port 62078
& $Python -m iostaskman scan
& $Python -m iostaskman identify $PhoneIP
```

A failed TCP test indicates that the standard wireless Lockdown port is not reachable; a RemotePairing service may still be available on a different advertised port. Discovery alone does not establish trust.

## 3. Existing trust (v0.2)

```powershell
& $Python -m iostaskman connect $PhoneIP
```

Expected: `state: trusted_lockdown`. Developer Mode can report true, false or null (unknown). If trust fails, check existing Apple pairing records and whether wireless connections are enabled. Do not proceed on the default Lockdown path until this succeeds.

## 4. Developer tunnel (v0.3)

```powershell
& $Python -m iostaskman tunnel $PhoneIP --hold 30
```

Expected: `state: developer_connected` and `instruments: true`. The command exits after the hold period; the monitor command opens its own session.

If you already have a separate RemotePairing record, see [wireless backend documentation](docs/WIRELESS.md) for the explicit RemotePairing options.

## 5. Live telemetry (v0.4)

```powershell
& $Python -m iostaskman monitor $PhoneIP --interval-ms 500 --samples 20
```

Expected: JSON telemetry samples from the iPhone. Missing metrics are null. Remove `--samples 20` for continuous monitoring; press Ctrl+C to stop.

## Troubleshooting

- No discovery: check Wi-Fi, Windows Firewall private-network permissions and router client isolation.
- Trust failure: confirm existing Apple host trust and wireless configuration.
- Tunnel failure: check Developer Mode, developer image availability and device/OS compatibility.
- Telemetry failure: save the exact error and note which stage last succeeded.

Do not publish pairing records, private keys, device identifiers or unredacted logs. No companion app or jailbreak is needed for a successful native wireless developer session. Automated Windows/Linux checks passed for v0.4.0; physical iPhone connectivity and measurement accuracy are not yet verified.
