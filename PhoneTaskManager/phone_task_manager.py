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

import json
import hmac
import secrets
import time
import logging
from logging.handlers import RotatingFileHandler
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


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


LOG_PATH = os.path.join(app_dir(), "PhoneTaskManager.log")

PAIR_TOKEN = secrets.token_hex(16)
logger = logging.getLogger('telemetry')
logger.setLevel(logging.INFO)
try:
    logger.addHandler(RotatingFileHandler(LOG_PATH, maxBytes=1024*1024, backupCount=3, encoding='utf-8'))
except OSError:
    logger.addHandler(logging.NullHandler())

data_queue = queue.Queue(maxsize=1)
log_queue = queue.Queue()


def log(msg):
    line = "{} {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    logger.info(msg)
    log_queue.put(line)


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
        if self.path != "/telemetry":
            self._send_json(404, {"status": "not_found"})
            return
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode("utf-8"), ("Bearer " + PAIR_TOKEN).encode("utf-8")):
            self.close_connection = True
            self._send_json(401, {"status": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if not 0 < length <= 16384:
            self.close_connection = True
            self._send_json(400, {"status": "invalid_length"})
            return
        body = self.rfile.read(length)
        try:
            data = json.loads(body.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON is not an object")
        except Exception as e:
            log("Rejected bad telemetry POST: {}".format(e))
            self._send_json(400, {"status": "bad_json"})
            return
        data["__received_at__"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            data_queue.put_nowait(data)
        except queue.Full:
            try:
                data_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                data_queue.put_nowait(data)
            except queue.Full:
                pass
        self._send_json(200, {"status": "ok"})

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Phone Task Manager")
        self.geometry("620x580")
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
        ttk.Button(header, text="Copy pairing token", command=self._copy_token).pack(anchor="w")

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

        self.last_seen = None
        self.server_error = None
        self.httpd = None
        self._start_server()
        self._update_addresses()
        self.after(250, self._poll)

    def _copy_token(self):
        self.clipboard_clear()
        self.clipboard_append(PAIR_TOKEN)
        dialog = tk.Toplevel(self)
        dialog.title("Pair iPhone")
        ttk.Label(dialog, text="Enter this token on your iPhone. It changes each PC app restart.").pack(padx=12, pady=8)
        entry = ttk.Entry(dialog, width=40)
        entry.insert(0, PAIR_TOKEN)
        entry.config(state="readonly")
        entry.pack(padx=12, pady=8)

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
        if int(self.log_text.index("end-1c").split(".")[0]) > 1000:
            self.log_text.delete("1.0", "101.0")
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
            self.after(100, lambda: messagebox.showerror(
                "Phone Task Manager",
                "Could not listen on port {}.\n\n{}\n\nClose the other program using this port and restart.".format(PORT, e)))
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
        self.last_seen = time.monotonic()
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
                text="{:.1f} GiB used of {:.1f} GiB ({:.1f} GiB free)".format(used, total, free))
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
                text="{:.1f} GiB used of {:.1f} GiB".format(ram_used, ram_total))
        else:
            self.ram_bar["value"] = 0
            self.ram_value.config(text="Not available")
        for key, var in self.detail_vars.items():
            val = data.get(key)
            var.set(str(val) if val is not None else "—")
        recv = data.get("__received_at__", "")
        self.status_label.config(
            text="Last update: {}   |   Waiting for next post...".format(recv))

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
        if self.last_seen is not None and time.monotonic() - self.last_seen > 6:
            self.status_label.config(text="Disconnected | displayed values are stale", style="Warn.TLabel")
        elif self.last_seen is not None:
            self.status_label.config(style="Status.TLabel")
        self.after(250, self._poll)


def main():
    log("Phone Task Manager starting")
    app = App()
    app.mainloop()
    log("Phone Task Manager closed")


if __name__ == "__main__":
    main()
