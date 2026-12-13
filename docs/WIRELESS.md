# IOSTaskMan Wi-Fi backend v0.1 — Discovery

Windows-first native developer-service backend, separate from the legacy companion app.

From the repository root on Windows (Python 3.11 or newer):

    py -3.11 -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements-wireless.txt
    .venv\Scripts\python.exe -m iostaskman scan
    .venv\Scripts\python.exe -m iostaskman identify 192.168.1.20

Replace the example address with your own phone's advertised address. Use the same trusted LAN, allow Python private-network access in Windows Firewall, and avoid guest networks with client isolation. An iPhone may need existing trust pairing and Wi-Fi connections enabled before it advertises lockdown. RemotePairing advertisements are listed separately and are not yet connectable by this backend. The identify command reads only public lockdown values where the device permits; null means unavailable. No USB fallback or pairing attempt is made.

Tests: `python -m unittest discover -s tests -v`. Physical device and Windows testing are pending.

Protocol foundation: https://github.com/doronz88/pymobiledevice3 (GPL-3.0-or-later). Review distribution/license obligations before bundling an EXE; dependencies are installed separately in this source preview.
