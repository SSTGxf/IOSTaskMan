import Foundation
import Network
import Combine

/// Streams telemetry JSON to the Phone Task Manager EXE on Seth's PC via HTTP POST.
/// Primary target is the PC's Tailscale address; falls back to the LAN address.
/// Also watches the network path to report Wi-Fi / Cellular / Offline.
class NetworkStreamer: ObservableObject {
    @Published var connectionStatus: String = "Disconnected"
    @Published var currentNetwork: String = "Offline"

    @Published var endpoint = UserDefaults.standard.string(forKey: "endpoint") ?? ""
    @Published var token = UserDefaults.standard.string(forKey: "pairToken") ?? ""
    private var inFlight = false
    private var started = false
    private let pathMonitor = NWPathMonitor()
    private let monitorQueue = DispatchQueue(label: "IdleSysMonPathMonitor")

    func start() {
        guard !started else { return }
        started = true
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
        guard !inFlight else { return }
        guard let url = URL(string: endpoint.trimmingCharacters(in: .whitespacesAndNewlines)),
              let scheme = url.scheme, ["http", "https"].contains(scheme), url.host != nil,
              !token.isEmpty else { connectionStatus = "Configure pairing"; return }
        UserDefaults.standard.set(endpoint, forKey: "endpoint")
        UserDefaults.standard.set(token, forKey: "pairToken")
        guard let data = try? JSONEncoder().encode(payload) else { return }
        inFlight = true
        post(data, to: url) { [weak self] ok in
            DispatchQueue.main.async {
                self?.inFlight = false
                self?.connectionStatus = ok ? "Connected" : "Waiting… (check address/token)"
            }
        }
    }

    private func post(_ data: Data, to url: URL, completion: @escaping (Bool) -> Void) {
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("Bearer " + token.trimmingCharacters(in: .whitespacesAndNewlines), forHTTPHeaderField: "Authorization")
        req.httpBody = data
        req.timeoutInterval = 2.0
        URLSession.shared.dataTask(with: req) { _, response, error in
            if error != nil { completion(false); return }
            let code = (response as? HTTPURLResponse)?.statusCode ?? 0
            completion((200...299).contains(code))
        }.resume()
    }
}
