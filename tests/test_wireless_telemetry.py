import unittest
from dataclasses import make_dataclass
from iostaskman.telemetry import (SampleDecoder, memory_metrics, normalize_power_storage,
                                  number, decode_system)

class TelemetryTests(unittest.TestCase):
    def setUp(self):
        self.attrs = make_dataclass("Attrs", ["vmUsedCount", "vmFreeCount", "physMemSize"])
        self.decoder = SampleDecoder(self.attrs, 500, 16384)

    def test_cpu_warmup_and_ram(self):
        row = {"System": [75, 25, 100], "SystemCPUUsage": {"CPU_TotalLoad": 42.5}, "CPUCount": 6}
        self.assertIsNone(self.decoder.ingest(row, 1))
        result = self.decoder.ingest(row, 1.5)
        self.assertEqual(result["cpu_percent"], 42.5)
        self.assertEqual(result["memory_used_percent_estimate"], 75)
        self.assertEqual(result["memory_used_bytes"], 75 * 16384)

    def test_split_rows_and_staleness(self):
        self.decoder.ingest({"System": [75, 25, 100]}, 1)
        self.decoder.ingest({"SystemCPUUsage": {"CPU_TotalLoad": 0}}, 1.1)
        result = self.decoder.ingest({"SystemCPUUsage": {"CPU_TotalLoad": 0}}, 1.5)
        self.assertEqual(result["cpu_percent"], 0)
        self.assertEqual(result["memory_used_percent_estimate"], 75)
        result = self.decoder.ingest({"SystemCPUUsage": {"CPU_TotalLoad": 5}}, 5)
        self.assertIsNone(result["memory_used_bytes"])

    def test_missing_and_incoherent_memory(self):
        result = memory_metrics({"vmUsedCount": 60, "vmFreeCount": 20, "physMemSize": 100}, 16384)
        self.assertIsNone(result["memory_used_percent_estimate"])
        self.assertIsNone(memory_metrics({"vmUsedCount": 80, "vmFreeCount": 20,
                                         "physMemSize": 100})["memory_used_bytes"])

    def test_bad_metrics(self):
        for value in (True, -1, 101, float("nan"), float("inf"), "42"):
            self.assertIsNone(number(value, 100))
        self.assertEqual(decode_system({"System": [1]}, self.attrs), {})

    def test_power_storage(self):
        result = normalize_power_storage({"BatteryCurrentCapacity": 0, "BatteryIsCharging": False},
                                         {"TotalDiskCapacity": 100, "TotalDataCapacity": 80,
                                          "TotalDataAvailable": 20})
        self.assertEqual(result["battery_percent"], 0)
        self.assertIs(result["battery_charging"], False)
        self.assertEqual(result["storage_data_available_bytes"], 20)
        self.assertIsNone(normalize_power_storage(None, None)["battery_percent"])
        self.assertIsNone(normalize_power_storage({}, {"TotalDataCapacity": 1,
                                                       "TotalDataAvailable": 2})["storage_data_available_bytes"])
