import SwiftUI
import UIKit

struct ContentView: View {
    @StateObject private var streamer = NetworkStreamer()
    @State private var currentStats: TelemetryPayload?
    @State private var monitor = SystemMonitor()
    @AppStorage("receiverAddress") private var receiverAddress = ""
    @State private var pairingCode = ""
    private let timer = Timer.publish(every: 2.0, on: .main, in: .common).autoconnect()

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            ScrollView {
            VStack(spacing: 18) {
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

                VStack(alignment: .leading, spacing: 10) {
                    TextField("PC IPv4 address", text: $receiverAddress)
                        .keyboardType(.decimalPad)
                        .autocorrectionDisabled()
                        .disabled(streamer.isPaired)
                    SecureField("Pairing code from PC", text: $pairingCode)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .disabled(streamer.isPaired)
                    Button(streamer.isPaired ? "Disconnect" : "Connect") {
                        if streamer.isPaired { streamer.disconnect() }
                        else {
                            streamer.pair(address: receiverAddress, code: pairingCode)
                            if streamer.isPaired { pairingCode = "" }
                        }
                    }
                    .buttonStyle(.borderedProminent)
                }
                .textFieldStyle(.roundedBorder)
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
                    Text("\(stats.deviceName)  •  \(stats.model)")
                        .font(.caption)
                        .foregroundColor(.gray)
                } else {
                    Text("Collecting telemetry…")
                        .foregroundColor(.gray)
                }
            }
            .padding()
            }
        }
        .preferredColorScheme(.dark)
        .onAppear {
            // Prevents iPhone from ever sleeping or locking while the app is open.
            UIApplication.shared.isIdleTimerDisabled = true
            streamer.start()
        }
        .onDisappear {
            UIApplication.shared.isIdleTimerDisabled = false
            streamer.disconnect()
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
