import Foundation
import Combine
import Network

private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

final class NetworkStreamer: ObservableObject {
    @Published private(set) var connectionStatus = "Not paired"
    @Published private(set) var currentNetwork = "Offline"
    @Published private(set) var isPaired = false

    private let pathMonitor = NWPathMonitor()
    private let monitorQueue = DispatchQueue(label: "IdleSysMonPathMonitor")
    private var started = false
    private var endpoint: URL?
    private var token = ""
    private var task: URLSessionDataTask?
    private var generation = UUID()
    private lazy var session = URLSession(configuration: .ephemeral, delegate: NoRedirect(), delegateQueue: nil)

    func start() {
        guard !started else { return }
        started = true
        pathMonitor.pathUpdateHandler = { [weak self] path in
            let net: String
            if path.status != .satisfied { net = "Offline" }
            else if path.usesInterfaceType(.wifi) { net = "Wi-Fi" }
            else if path.usesInterfaceType(.cellular) { net = "Cellular" }
            else { net = "Connected" }
            DispatchQueue.main.async { self?.currentNetwork = net }
        }
        pathMonitor.start(queue: monitorQueue)
    }

    func pair(address: String, code: String) {
        disconnect()
        let host = address.trimmingCharacters(in: .whitespacesAndNewlines)
        let parts = host.split(separator: ".", omittingEmptySubsequences: false)
        let octets = parts.compactMap { UInt8($0) }
        guard parts.count == 4, octets.count == 4,
              octets.map({ String($0) }).joined(separator: ".") == host,
              octets[0] == 10 || (octets[0] == 172 && (16...31).contains(octets[1])) ||
              (octets[0] == 192 && octets[1] == 168) ||
              (octets[0] == 100 && (64...127).contains(octets[1])),
              let url = URL(string: "http://\(host):8081/telemetry") else {
            connectionStatus = "Enter a LAN or Tailscale IPv4 address"
            return
        }
        let cleanCode = code.trimmingCharacters(in: .whitespacesAndNewlines)
        guard cleanCode.count == 32, cleanCode.utf8.allSatisfy({
            (65...90).contains($0) || (97...122).contains($0) ||
            (48...57).contains($0) || $0 == 45 || $0 == 95
        }) else {
            connectionStatus = "Enter the PC pairing code"
            return
        }
        endpoint = url
        token = cleanCode
        isPaired = true
        connectionStatus = "Connecting…"
    }

    func disconnect() {
        generation = UUID()
        task?.cancel()
        task = nil
        endpoint = nil
        token = ""
        isPaired = false
        connectionStatus = "Not paired"
    }

    func send(_ payload: TelemetryPayload) {
        guard task == nil, let endpoint = endpoint,
              let data = try? JSONEncoder().encode(payload) else { return }
        var req = URLRequest(url: endpoint)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        req.httpBody = data
        req.timeoutInterval = 4
        let currentGeneration = generation
        task = session.dataTask(with: req) { [weak self] _, response, error in
            DispatchQueue.main.async {
                guard let self = self, self.generation == currentGeneration else { return }
                self.task = nil
                let status = (response as? HTTPURLResponse)?.statusCode ?? 0
                if status == 401 {
                    self.disconnect()
                    self.connectionStatus = "Pairing rejected — check PC code"
                } else if error == nil && status == 200 {
                    self.connectionStatus = "Connected"
                } else {
                    self.connectionStatus = "Waiting for PC (\(status == 0 ? "network" : String(status)))"
                }
            }
        }
        task?.resume()
    }
}
