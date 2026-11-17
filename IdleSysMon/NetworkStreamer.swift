import Foundation
import Network

/// Streams telemetry JSON to the Phone Task Manager EXE on Seth's PC via HTTP POST.
/// Primary target is the PC's Tailscale address; falls back to the LAN address.
/// Also watches the network path to report Wi-Fi / Cellular / Offline.
class NetworkStreamer: ObservableObject {
    @Published var connectionStatus: String = "Disconnected"
    @Published var currentNetwork: String = "Offline"

    private let primaryURL = URL(string: "http://100.82.180.53:8081/telemetry")!
    private let fallbackURL = URL(string: "http://10.0.0.233:8081/telemetry")!
    private let pathMonitor = NWPathMonitor()
    private let monitorQueue = DispatchQueue(label: "IdleSysMonPathMonitor")

    func start() {
        pathMonitor.pathUpdateHandler = { [weak self] path in
            let net: String
            if path.status != .satisfied {
                net = "Offline"
            } else if path.usesInterfaceType(.wifi) {
                net = "Wi-Fi"
            } else if path.usesInterfaceType(.cellular) {
                net = "Cellular"
            } else {
                net = "Wi-Fi"
            }
            DispatchQueue.main.async {
                self?.currentNetwork = net
            }
        }
        pathMonitor.start(queue: monitorQueue)
    }

    func send(_ payload: TelemetryPayload) {
        guard let data = try? JSONEncoder().encode(payload) else { return }
        let fallback = fallbackURL
        post(data, to: primaryURL) { [weak self] ok in
            if ok {
                DispatchQueue.main.async { self?.connectionStatus = "Connected" }
            } else {
                self?.post(data, to: fallback) { [weak self] ok2 in
                    DispatchQueue.main.async {
                        self?.connectionStatus = ok2 ? "Connected (Wi-Fi)" : "Waiting…"
                    }
                }
            }
        }
    }

    private func post(_ data: Data, to url: URL, completion: @escaping (Bool) -> Void) {
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = data
        req.timeoutInterval = 2.0
        URLSession.shared.dataTask(with: req) { _, response, error in
            if error != nil { completion(false); return }
            let code = (response as? HTTPURLResponse)?.statusCode ?? 0
            completion((200...299).contains(code))
        }.resume()
    }
}
