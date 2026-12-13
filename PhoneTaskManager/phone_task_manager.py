"""Phone Task Manager - Windows desktop app that displays iPhone telemetry.

The iPhone sends telemetry JSON via an iOS Shortcut (HTTP POST) to this PC.
This app listens on port 8081 and shows the latest values in a
Task Manager-style window. The phone is the data source; this EXE is the
display, like opening Task Manager but seeing the phone instead of the PC.

Optional telemetry fields (shown when present, "Not available" when absent):
  cpu_percent (0-100), memory_used_gb, memory_total_gb.
These cannot come through the iOS Shortcut path, but App Store diagnostic
apps can read system-wide CPU load and RAM on the phone itself, so the EXE
is ready to display them if a different phone-side source sends them later.
"""

import hmac
import json
import math
import secrets
import time
import os
import queue
import socket
import sys
import threading
import tkinter as tk
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tkinter import messagebox, scrolledtext, ttk

PORT = 8081
MAX_BODY = 8192
PAIRING_TOKEN = secrets.token_urlsafe(24)
STALE_SECONDS = 8

def valid_telemetry(data):
    if not isinstance(data, dict) or not isinstance(data.get("device_name"), str) or not data["device_name"].strip():
        return False
    for key in ("device_name", "model", "ios_version", "battery_state", "network", "timestamp", "thermal_state"):
        if key in data and (not isinstance(data[key], str) or len(data[key]) > 256):
            return False
    for key in ("battery_level", "cpu_percent", "storage_free_gb", "storage_total_gb", "memory_used_gb", "memory_total_gb"):
        value = data.get(key)
        if value is None:
            continue
        if type(value) not in (int, float) or not 0 <= value <= (100 if key in ("battery_level", "cpu_percent") else 1000000) or not math.isfinite(value):
            return False
    for used, total in (("memory_used_gb", "memory_total_gb"), ("storage_free_gb", "storage_total_gb")):
        if data.get(used) is not None and data.get(total) is not None and data[used] > data[total]:
            return False
    return True


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


LOG_PATH = os.path.join(app_dir(), "PhoneTaskManager.log")

data_queue = queue.Queue(maxsize=64)
log_queue = queue.Queue(maxsize=256)

def offer(q, value):
    try:
        q.put_nowait(value)
    except queue.Full:
        pass


def log(msg):
    line = "{} {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    offer(log_queue, line)


def local_ipv4_addresses():
    ips = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip not in ips:
            ips.insert(0, ip)
    except Exception:
        pass
    return ips


class TelemetryHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def do_POST(self):
        self.close_connection = True
        if self.path != "/telemetry":
            self._send_json(404, {"status": "not_found"})
            return
        supplied = self.headers.get("Authorization", "")
        if not hmac.compare_digest(supplied.encode("utf-8"), ("Bearer " + PAIRING_TOKEN).encode("utf-8")):
            self._send_json(401, {"status": "pairing_required"})
            return
        if self.headers.get("Transfer-Encoding"):
            self._send_json(400, {"status": "unsupported_encoding"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= MAX_BODY:
            self._send_json(413 if length > MAX_BODY else 400, {"status": "invalid_length"})
            return
        try:
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError("truncated body")
            data = json.loads(body.decode("utf-8"))
            if not valid_telemetry(data):
                raise ValueError("invalid telemetry")
        except (ValueError, UnicodeError, OSError, RecursionError):
            self._send_json(400, {"status": "invalid_telemetry"})
            return
        data["__received_at__"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        data["__received_monotonic__"] = time.monotonic()
        try:
            data_queue.put_nowait(data)
        except queue.Full:
            self._send_json(503, {"status": "receiver_busy"})
            return
        # Do not log device identity or raw telemetry for every sample.
        self._send_json(200, {"status": "ok"})

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Phone Task Manager")
        self.geometry("760x660")
        self.minsize(540, 500)
        self.configure(bg="#1e1e1e")

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#1e1e1e")
        style.configure("TLabel", background="#1e1e1e", foreground="#e8e8e8",
                        font=("Segoe UI", 10))
        style.configure("TNotebook", background="#1e1e1e", borderwidth=0)
        style.configure("TNotebook.Tab", background="#2d2d2d", foreground="#d0d0d0",
                        padding=(12, 6), font=("Segoe UI", 10))
        style.map("TNotebook.Tab", background=[("selected", "#0078d4")],
                  foreground=[("selected", "#ffffff")])
        style.configure("Horizontal.TProgressbar", background="#0078d4",
                        troughcolor="#2d2d2d", bordercolor="#2d2d2d", thickness=18)
        style.configure("Status.TLabel", background="#1e1e1e", foreground="#9cdcfe",
                        font=("Segoe UI", 9))
        style.configure("Warn.TLabel", background="#1e1e1e", foreground="#ff7b7b",
                        font=("Segoe UI", 10, "bold"))

        header = ttk.Frame(self, padding=(12, 10, 12, 4))
        header.pack(fill="x")
        title = ttk.Label(header, text="Phone Task Manager",
                          font=("Segoe UI", 14, "bold"))
        title.pack(anchor="w")
        self.status_label = ttk.Label(header, text="", style="Status.TLabel")
        self.status_label.pack(anchor="w")
        self.addr_label = ttk.Label(header, text="", style="Status.TLabel")
        self.addr_label.pack(anchor="w")
        ttk.Label(header, text="Pairing code (changes when receiver restarts):").pack(anchor="w")
        code_row = ttk.Frame(header)
        code_row.pack(fill="x")
        code = ttk.Entry(code_row, width=36)
        code.insert(0, PAIRING_TOKEN)
        code.configure(state="readonly")
        code.pack(side="left")
        ttk.Button(code_row, text="Copy code", command=self._copy_code).pack(side="left", padx=6)
        self.last_received = None

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=8)

        self.perf = ttk.Frame(self.nb, padding=12)
        self.details = ttk.Frame(self.nb, padding=12)
        self.logtab = ttk.Frame(self.nb, padding=8)
        self.nb.add(self.perf, text="Performance")
        self.nb.add(self.details, text="Details")
        self.nb.add(self.logtab, text="Log")

        self._build_performance()
        self._build_details()
        self._build_log()

        self.server_error = None
        self.httpd = None
        self._start_server()
        self._update_addresses()
        self.after(250, self._poll)

    def _copy_code(self):
        self.clipboard_clear()
        self.clipboard_append(PAIRING_TOKEN)

    def _build_performance(self):
        ttk.Label(self.perf, text="Battery",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.batt_bar = ttk.Progressbar(
            self.perf, orient="horizontal", length=400, mode="determinate",
            maximum=100, style="Horizontal.TProgressbar")
        self.batt_bar.pack(fill="x", pady=(4, 2))
        self.batt_value = ttk.Label(self.perf, text="—")
        self.batt_value.pack(anchor="w")
        ttk.Label(self.perf, text="Storage",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(16, 0))
        self.stor_bar = ttk.Progressbar(
            self.perf, orient="horizontal", length=400, mode="determinate",
            maximum=100, style="Horizontal.TProgressbar")
        self.stor_bar.pack(fill="x", pady=(4, 2))
        self.stor_value = ttk.Label(self.perf, text="—")
        self.stor_value.pack(anchor="w")
        ttk.Label(self.perf, text="CPU",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(16, 0))
        self.cpu_bar = ttk.Progressbar(
            self.perf, orient="horizontal", length=400, mode="determinate",
            maximum=100, style="Horizontal.TProgressbar")
        self.cpu_bar.pack(fill="x", pady=(4, 2))
        self.cpu_value = ttk.Label(self.perf, text="Not available")
        self.cpu_value.pack(anchor="w")
        ttk.Label(self.perf, text="Memory (RAM)",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(16, 0))
        self.ram_bar = ttk.Progressbar(
            self.perf, orient="horizontal", length=400, mode="determinate",
            maximum=100, style="Horizontal.TProgressbar")
        self.ram_bar.pack(fill="x", pady=(4, 2))
        self.ram_value = ttk.Label(self.perf, text="Not available")
        self.ram_value.pack(anchor="w")

    def _build_details(self):
        self.detail_vars = {}
        rows = [
            ("device_name", "Device name"),
            ("model", "Model"),
            ("ios_version", "iOS version"),
            ("network", "Network"),
            ("thermal_state", "Thermal state"),
            ("timestamp", "Phone timestamp"),
            ("__received_at__", "Last updated (PC time)"),
        ]
        for i, (key, label) in enumerate(rows):
            ttk.Label(self.details, text=label + ":").grid(
                row=i, column=0, sticky="w", pady=4)
            var = tk.StringVar(value="—")
            self.detail_vars[key] = var
            ttk.Label(self.details, textvariable=var).grid(
                row=i, column=1, sticky="w", padx=(10, 0), pady=4)

    def _build_log(self):
        self.log_text = scrolledtext.ScrolledText(
            self.logtab, bg="#111111", fg="#d0d0d0", font=("Consolas", 9),
            state="disabled", wrap="word")
        self.log_text.pack(fill="both", expand=True)

    def _append_log(self, line):
        self.log_text.config(state="normal")
        self.log_text.insert("end", line + "\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _start_server(self):
        try:
            self.httpd = ThreadingHTTPServer(("0.0.0.0", PORT), TelemetryHandler)
        except OSError as e:
            self.server_error = str(e)
            log("ERROR: could not start HTTP listener on port {}: {}".format(PORT, e))
            self.status_label.config(
                text="ERROR: port {} is already in use - close the other app and restart.".format(PORT),
                style="Warn.TLabel")
            self.after(100, lambda error=str(e): messagebox.showerror(
                "Phone Task Manager",
                "Could not listen on port {}.\n\n{}\n\nClose the other program using this port and restart.".format(PORT, error)))
            return
        t = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        t.start()
        log("Listening on 0.0.0.0:{}".format(PORT))

    def _update_addresses(self):
        ips = local_ipv4_addresses()
        if ips:
            urls = "   ".join(
                "http://{}:{}/telemetry".format(ip, PORT) for ip in ips)
            self.addr_label.config(text="Phone posts to:  " + urls)
        else:
            self.addr_label.config(
                text="Phone posts to:  http://<this-PC-IP>:{}/telemetry".format(PORT))
        if not self.server_error:
            self.status_label.config(text="Waiting for phone data...")

    def _apply_data(self, data):
        batt = data.get("battery_level")
        if isinstance(batt, (int, float)):
            self.batt_bar["value"] = max(0, min(100, batt))
            state = data.get("battery_state") or ""
            suffix = " (" + str(state) + ")" if state else ""
            self.batt_value.config(text="{}%{}".format(int(batt), suffix))
        else:
            self.batt_bar["value"] = 0
            self.batt_value.config(text="—")
        total = data.get("storage_total_gb")
        free = data.get("storage_free_gb")
        if isinstance(total, (int, float)) and isinstance(free, (int, float)) and total > 0:
            used = max(0.0, total - free)
            pct = max(0.0, min(100.0, used / total * 100.0))
            self.stor_bar["value"] = pct
            self.stor_value.config(
                text="{:.1f} GB used of {:.1f} GB ({:.1f} GB free)".format(used, total, free))
        else:
            self.stor_bar["value"] = 0
            self.stor_value.config(text="—")
        cpu = data.get("cpu_percent")
        if isinstance(cpu, (int, float)):
            self.cpu_bar["value"] = max(0, min(100, cpu))
            self.cpu_value.config(text="{}%".format(int(cpu)))
        else:
            self.cpu_bar["value"] = 0
            self.cpu_value.config(text="Not available")
        ram_total = data.get("memory_total_gb")
        ram_used = data.get("memory_used_gb")
        if isinstance(ram_total, (int, float)) and isinstance(ram_used, (int, float)) and ram_total > 0:
            pct = max(0.0, min(100.0, ram_used / ram_total * 100.0))
            self.ram_bar["value"] = pct
            self.ram_value.config(
                text="{:.1f} GB used of {:.1f} GB".format(ram_used, ram_total))
        else:
            self.ram_bar["value"] = 0
            self.ram_value.config(text="Not available")
        for key, var in self.detail_vars.items():
            val = data.get(key)
            var.set(str(val) if val is not None else "—")
        recv = data.get("__received_at__", "")
        self.last_received = data["__received_monotonic__"]
        self.status_label.config(text="Connected | Last update: {}".format(recv))

    def _poll(self):
        while True:
            try:
                data = data_queue.get_nowait()
            except queue.Empty:
                break
            self._apply_data(data)
        while True:
            try:
                line = log_queue.get_nowait()
            except queue.Empty:
                break
            self._append_log(line)
        if self.last_received is not None and time.monotonic() - self.last_received > STALE_SECONDS:
            self.status_label.config(text="Disconnected | Values shown are stale")
        self.after(250, self._poll)


def main():
    log("Phone Task Manager starting")
    app = App()
    app.mainloop()
    log("Phone Task Manager closed")


if __name__ == "__main__":
    main()
