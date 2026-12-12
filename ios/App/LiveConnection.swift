import Foundation

enum MediaKind: UInt8 {
    case audio = 0x01
    case screenshot = 0x02
}

func liveMessage(kind: MediaKind, capturedAtMilliseconds: UInt64, payload: Data) -> Data {
    var message = Data([kind.rawValue])
    withUnsafeBytes(of: capturedAtMilliseconds.bigEndian) { message.append(contentsOf: $0) }
    message.append(payload)
    return message
}

enum LiveMode: String, Encodable {
    case tap, auto
}

final class LiveConnection: @unchecked Sendable {
    enum ConnectionError: LocalizedError {
        case missingServer
        case invalidMessage(String)

        var errorDescription: String? {
            switch self {
            case .missingServer: "Configura LIVE_URL a Xcode."
            case .invalidMessage(let detail): "El servidor ha enviat un missatge no vàlid: \(detail)"
            }
        }
    }

    var onDisplayState: (@Sendable (DisplayState) -> Void)?

    private let url: URL
    private let accessToken: @Sendable () async throws -> String
    private let session = URLSession(configuration: .default)
    private var task: URLSessionWebSocketTask?
    private var receiveTask: Task<Void, Never>?
    private var watchdogTask: Task<Void, Never>?
    private var reconnectTask: Task<Void, Never>?
    private var stopped = true
    private var isScreenshotInFlight = false
    private var isDisplayVisible = false
    private var isHelloSent = false
    private var mode: LiveMode
    private var backoffSeconds: UInt64 = 1
    private let lock = NSLock()

    init(mode: LiveMode, accessToken: @escaping @Sendable () async throws -> String) throws {
        guard let value = Bundle.main.object(forInfoDictionaryKey: "LIVE_URL") as? String,
            let url = URL(string: value),
            let scheme = url.scheme, ["ws", "wss"].contains(scheme),
            url.host != nil
        else { throw ConnectionError.missingServer }
        self.url = url
        self.mode = mode
        self.accessToken = accessToken
    }

    func start() {
        lock.withLock {
            stopped = false
            backoffSeconds = 1
        }
        connect()
    }

    func stop() {
        let handles = lock.withLock {
            () -> (URLSessionWebSocketTask?, Task<Void, Never>?, Task<Void, Never>?, Task<Void, Never>?) in
            stopped = true
            let current = (task, receiveTask, watchdogTask, reconnectTask)
            task = nil
            receiveTask = nil
            watchdogTask = nil
            reconnectTask = nil
            return current
        }
        handles.1?.cancel()
        handles.2?.cancel()
        handles.3?.cancel()
        handles.0?.cancel(with: .normalClosure, reason: nil)
    }

    func switchMode(to newMode: LiveMode) {
        let handles = lock.withLock {
            () -> (URLSessionWebSocketTask?, Task<Void, Never>?, Task<Void, Never>?)? in
            mode = newMode
            isDisplayVisible = false
            if !stopped {
                let current = (task, receiveTask, reconnectTask)
                task = nil
                receiveTask = nil
                reconnectTask = nil
                backoffSeconds = 1
                return current
            }
            return nil
        }
        if let handles {
            handles.1?.cancel()
            handles.2?.cancel()
            handles.0?.cancel(with: .normalClosure, reason: nil)
            onDisplayState?(.hidden)
            connect()
        }
    }

    private var isStreaming: Bool {
        isHelloSent && (mode == .auto || isDisplayVisible)
    }

    var canSendScreenshot: Bool {
        lock.withLock { task != nil && isStreaming && !isScreenshotInFlight }
    }

    func requestCheck() {
        let socket = lock.withLock { () -> URLSessionWebSocketTask? in
            isDisplayVisible = true
            return task
        }
        socket?.send(.string(#"{"type":"check"}"#)) { _ in }
    }

    func send(kind: MediaKind, capturedAtMilliseconds: UInt64, payload: Data) {
        let socket = lock.withLock { () -> URLSessionWebSocketTask? in
            if isStreaming, kind == .screenshot { isScreenshotInFlight = true }
            return isStreaming ? task : nil
        }
        socket?.send(
            .data(liveMessage(kind: kind, capturedAtMilliseconds: capturedAtMilliseconds, payload: payload))
        ) { [weak self] _ in
            if kind == .screenshot { self?.lock.withLock { self?.isScreenshotInFlight = false } }
        }
    }

    private func connect() {
        let socket = session.webSocketTask(with: url)
        lock.withLock {
            task = socket
            isHelloSent = false
            isScreenshotInFlight = false
        }
        socket.resume()
        Task { [weak self, socket] in
            do {
                if let self {
                    try await self.sendHello(on: socket)
                    self.lock.withLock { self.isHelloSent = self.task === socket }
                }
            } catch {
                socket.cancel(with: .policyViolation, reason: nil)
            }
        }
        armWatchdog()
        let receiver = Task { [weak self, socket] in
            if let self { await self.receiveLoop(socket) }
        }
        lock.withLock { receiveTask = receiver }
    }

    private func receiveLoop(_ socket: URLSessionWebSocketTask) async {
        while !Task.isCancelled {
            do {
                let message = try await socket.receive()
                armWatchdog()
                switch message {
                case .string(let text):
                    let state = try decode(text)
                    lock.withLock {
                        backoffSeconds = 1
                        isDisplayVisible = state != .hidden
                    }
                    onDisplayState?(state)
                case .data:
                    throw ConnectionError.invalidMessage("binary del servidor")
                @unknown default:
                    throw ConnectionError.invalidMessage("desconegut")
                }
            } catch {
                let isCurrentSocket = lock.withLock { task === socket }
                if !Task.isCancelled && isCurrentSocket {
                    lock.withLock { isDisplayVisible = false }
                    onDisplayState?(.hidden)
                    scheduleReconnect()
                }
                return
            }
        }
    }

    private func scheduleReconnect() {
        let delay = lock.withLock { () -> UInt64 in
            let current = backoffSeconds
            backoffSeconds = min(backoffSeconds * 2, 10)
            return current
        }
        let timer = Task { [weak self] in
            try? await Task.sleep(nanoseconds: delay * 1_000_000_000)
            guard let self, !Task.isCancelled else { return }
            if self.lock.withLock({ !self.stopped }) { self.connect() }
        }
        lock.withLock { reconnectTask = timer }
    }

    private func armWatchdog() {
        let timer = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 5_000_000_000)
            guard let self, !Task.isCancelled else { return }
            self.lock.withLock { self.isDisplayVisible = false }
            self.onDisplayState?(.hidden)
        }
        lock.withLock {
            watchdogTask?.cancel()
            watchdogTask = timer
        }
    }

    private struct Hello: Encodable {
        let type = "hello"
        let `protocol` = 1
        let platform = "ios"
        let mode: LiveMode
        let accessToken: String

        enum CodingKeys: String, CodingKey {
            case type, `protocol`, platform, mode
            case accessToken = "access_token"
        }
    }

    private func sendHello(on socket: URLSessionWebSocketTask) async throws {
        let hello = Hello(mode: lock.withLock { mode }, accessToken: try await accessToken())
        try await socket.send(.string(String(decoding: try JSONEncoder().encode(hello), as: UTF8.self)))
    }

    private struct DisplayWire: Decodable {
        let type: String
        let state: String
        let verdict: String?
        let claim: String?
        let reason: String?
        let sources: [SourceWire]?
    }

    private func decode(_ text: String) throws -> DisplayState {
        guard let wire = try? JSONDecoder().decode(DisplayWire.self, from: Data(text.utf8)),
            wire.type == "display"
        else {
            throw ConnectionError.invalidMessage(text.prefix(80).description)
        }
        switch wire.state {
        case "hidden": return .hidden
        case "listening": return .listening(since: Date())
        case "verdict":
            guard let raw = wire.verdict, let verdict = Verdict(rawValue: raw),
                let claim = wire.claim, let reason = wire.reason, let sources = wire.sources
            else {
                throw ConnectionError.invalidMessage(text.prefix(80).description)
            }
            return .verdict(
                verdict, claim: claim, reason: reason, sources: Array(sources.webSources.prefix(1)))
        default:
            throw ConnectionError.invalidMessage(text.prefix(80).description)
        }
    }
}
