import Foundation
import Darwin
import UIKit

/// Payload exactly matching the Phone Task Manager EXE's expected JSON field names (snake_case).
struct TelemetryPayload: Codable {
    let deviceName: String
    let model: String
    let iosVersion: String
    let batteryLevel: Int
    let batteryState: String
    let storageFreeGb: Double
    let storageTotalGb: Double
    let network: String
    let timestamp: String
    let cpuPercent: Double
    let memoryUsedGb: Double
    let memoryTotalGb: Double
    let thermalState: String

    enum CodingKeys: String, CodingKey {
        case deviceName = "device_name"
        case model
        case iosVersion = "ios_version"
        case batteryLevel = "battery_level"
        case batteryState = "battery_state"
        case storageFreeGb = "storage_free_gb"
        case storageTotalGb = "storage_total_gb"
        case network
        case timestamp
        case cpuPercent = "cpu_percent"
        case memoryUsedGb = "memory_used_gb"
        case memoryTotalGb = "memory_total_gb"
        case thermalState = "thermal_state"
    }
}

class SystemMonitor {
    /// Previous per-CPU tick counts [user, system, idle, nice] for CPU % diffing.
    private var previousTicks: [[UInt32]] = []

    init() {
        UIDevice.current.isBatteryMonitoringEnabled = true
    }

    func collect(network: String) -> TelemetryPayload {
        let mem = getRAMUsage()
        let storage = getStorage()
        return TelemetryPayload(
            deviceName: UIDevice.current.name,
            model: deviceModelName(),
            iosVersion: UIDevice.current.systemVersion,
            batteryLevel: batteryLevelPercent(),
            batteryState: batteryStateString(),
            storageFreeGb: storage.free,
            storageTotalGb: storage.total,
            network: network,
            timestamp: ISO8601DateFormatter().string(from: Date()),
            cpuPercent: getCPUUsage(),
            memoryUsedGb: mem.used,
            memoryTotalGb: mem.total,
            thermalState: thermalString()
        )
    }

    // MARK: - CPU (device-wide, via Mach host_processor_info)

    private func getCPUUsage() -> Double {
        var cpuCount: natural_t = 0
        var cpuInfo: processor_info_array_t?
        var cpuInfoCount: mach_msg_type_number_t = 0

        let result = host_processor_info(
            mach_host_self(),
            PROCESSOR_CPU_LOAD_INFO,
            &cpuCount,
            &cpuInfo,
            &cpuInfoCount
        )
        guard result == KERN_SUCCESS, let info = cpuInfo else { return 0.0 }

        // host_processor_info allocates memory we must free.
        defer {
            let size = vm_size_t(cpuInfoCount) * vm_size_t(MemoryLayout<integer_t>.size)
            vm_deallocate(mach_task_self_, vm_address_t(bitPattern: UnsafeRawPointer(info)), size)
        }

        let ticksPerCPU = Int(CPU_STATE_MAX) // 4: user, system, idle, nice
        guard Int(cpuInfoCount) >= Int(cpuCount) * ticksPerCPU else { return 0.0 }
        var current: [[UInt32]] = []
        current.reserveCapacity(Int(cpuCount))
        for i in 0..<Int(cpuCount) {
            let base = i * ticksPerCPU
            var ticks: [UInt32] = []
            for j in 0..<ticksPerCPU {
                ticks.append(UInt32(bitPattern: info[base + j]))
            }
            current.append(ticks)
        }

        defer { previousTicks = current }
        guard previousTicks.count == current.count, !previousTicks.isEmpty else {
            return 0.0 // First sample establishes the baseline; no diff yet.
        }

        var totalDiff: Double = 0
        var idleDiff: Double = 0
        for (prev, cur) in zip(previousTicks, current) {
            for j in 0..<ticksPerCPU {
                let diff = Double(cur[j] &- prev[j])
                totalDiff += diff
                if j == CPU_STATE_IDLE { idleDiff += diff }
            }
        }
        guard totalDiff > 0 else { return 0.0 }
        return max(0.0, min(100.0, (1.0 - idleDiff / totalDiff) * 100.0))
    }

    // MARK: - RAM (device-wide, via Mach host_statistics64)

    private func getRAMUsage() -> (used: Double, total: Double) {
        let totalGB = Double(ProcessInfo.processInfo.physicalMemory) / 1_073_741_824.0
        var stats = vm_statistics64()
        var count = mach_msg_type_number_t(
            MemoryLayout<vm_statistics64_data_t>.size / MemoryLayout<integer_t>.size
        )
        let capacity = Int(count)
        let result = withUnsafeMutablePointer(to: &stats) {
            $0.withMemoryRebound(to: integer_t.self, capacity: capacity) {
                host_statistics64(mach_host_self(), HOST_VM_INFO64, $0, &count)
            }
        }
        guard result == KERN_SUCCESS else { return (0, totalGB) }

        let pageSize = Double(vm_kernel_page_size)
        let usedBytes = (Double(stats.active_count)
            + Double(stats.wire_count)
            + Double(stats.compressor_page_count)) * pageSize
        return (usedBytes / 1_073_741_824.0, totalGB)
    }

    // MARK: - Battery / thermal / storage / identity

    private func batteryLevelPercent() -> Int {
        let level = UIDevice.current.batteryLevel
        guard level >= 0 else { return 0 }
        return Int(level * 100)
    }

    private func batteryStateString() -> String {
        switch UIDevice.current.batteryState {
        case .charging: return "charging"
        case .full: return "full"
        case .unplugged: return "not charging"
        case .unknown: return "unknown"
        @unknown default: return "unknown"
        }
    }

    private func thermalString() -> String {
        switch ProcessInfo.processInfo.thermalState {
        case .nominal: return "Nominal"
        case .fair: return "Fair"
        case .serious: return "Serious"
        case .critical: return "Critical"
        @unknown default: return "Unknown"
        }
    }

    private func getStorage() -> (free: Double, total: Double) {
        do {
            let attrs = try FileManager.default.attributesOfFileSystem(forPath: NSHomeDirectory())
            let free = (attrs[.systemFreeSize] as? NSNumber)?.doubleValue ?? 0
            let total = (attrs[.systemSize] as? NSNumber)?.doubleValue ?? 0
            return (free / 1_073_741_824.0, total / 1_073_741_824.0)
        } catch {
            return (0, 0)
        }
    }

    private func deviceModelName() -> String {
        var size = 0
        sysctlbyname("hw.machine", nil, &size, nil, 0)
        var machine = [CChar](repeating: 0, count: size)
        sysctlbyname("hw.machine", &machine, &size, nil, 0)
        let identifier = String(cString: machine)
        // Marketing names for the models Seth owns/uses; anything else falls back to hw.machine.
        let mapping: [String: String] = [
            "iPhone17,5": "iPhone 16e",
            "iPhone17,3": "iPhone 16",
            "iPhone17,4": "iPhone 16 Plus",
            "iPhone17,1": "iPhone 16 Pro",
            "iPhone17,2": "iPhone 16 Pro Max"
        ]
        return mapping[identifier] ?? identifier
    }
}
