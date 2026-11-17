import SwiftUI

struct ContentView: View {
    @StateObject private var streamer = NetworkStreamer()
    @State private var currentStats: TelemetryPayload?
    private let monitor = SystemMonitor()
    private let timer = Timer.publish(every: 2.0, on: .main, in: .common).autoconnect()

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            VStack(spacing: 24) {
                HStack {
                    Text("IDLESYSMON")
                        .font(.headline)
                        .foregroundColor(.gray)
                    Spacer()
                    Text(streamer.connectionStatus)
                        .font(.caption)
                        .foregroundColor(streamer.connectionStatus.hasPrefix("Connected") ? .green : .orange)
                }
                .padding(.horizontal)

                if let stats = currentStats {
                    HStack(spacing: 20) {
                        MetricCard(title: "CPU LOAD", value: String(format: "%.1f%%", stats.cpuPercent), color: .cyan)
                        MetricCard(title: "RAM USED", value: String(format: "%.1f / %.0f GB", stats.memoryUsedGb, stats.memoryTotalGb), color: .purple)
                    }
                    HStack(spacing: 20) {
                        MetricCard(title: "BATTERY", value: "\(stats.batteryLevel)% \(stats.batteryState)", color: .green)
                        MetricCard(title: "THERMAL", value: stats.thermalState, color: .yellow)
                    }
                    HStack(spacing: 20) {
                        MetricCard(title: "STORAGE FREE", value: String(format: "%.1f GB", stats.storageFreeGb), color: .blue)
                        MetricCard(title: "NETWORK", value: stats.network, color: .orange)
                    }
                    Text("Streaming to PC  •  \(stats.deviceName)  •  \(stats.model)")
                        .font(.caption)
                        .foregroundColor(.gray)
                } else {
                    Text("Collecting telemetry…")
                        .foregroundColor(.gray)
                }
            }
            .padding()
        }
        .onAppear {
            // Prevents iPhone from ever sleeping or locking while the app is open.
            UIApplication.shared.isIdleTimerDisabled = true
            streamer.start()
        }
        .onReceive(timer) { _ in
            let stats = monitor.collect(network: streamer.currentNetwork)
            currentStats = stats
            streamer.send(stats)
        }
    }
}

struct MetricCard: View {
    let title: String
    let value: String
    let color: Color

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title)
                .font(.caption)
                .foregroundColor(.gray)
            Text(value)
                .font(.system(size: 28, weight: .bold, design: .monospaced))
                .foregroundColor(color)
                .minimumScaleFactor(0.6)
                .lineLimit(1)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding()
        .background(Color(white: 0.1))
        .cornerRadius(12)
    }
}
