import CoreMedia
@preconcurrency import ScreenCaptureKit
import SwiftUI

final class CapturePipeline: @unchecked Sendable {
    private let packer = AudioPacker()
    private let sampler = FrameSampler()
    private let connection: LiveConnection
    private let onError: @Sendable (Error) -> Void

    init(connection: LiveConnection, onError: @escaping @Sendable (Error) -> Void) {
        self.connection = connection
        self.onError = onError
    }

    func audio(_ buffer: CMSampleBuffer, milliseconds: UInt64) {
        do {
            for (piece, timestamp) in try packer.pack(buffer, milliseconds: milliseconds) {
                connection.send(kind: .audio, capturedAtMilliseconds: timestamp, payload: piece)
            }
        } catch { onError(error) }
    }

    func screen(_ buffer: CMSampleBuffer, milliseconds: UInt64) {
        guard connection.canSendScreenshot else { return }
        do {
            if let jpeg = try sampler.sample(buffer, milliseconds: milliseconds) {
                connection.send(kind: .screenshot, capturedAtMilliseconds: milliseconds, payload: jpeg)
            }
        } catch { onError(error) }
    }
}

@MainActor
final class FactCheckMode: ObservableObject {
    typealias AccessToken = @Sendable () async throws -> String

    enum Phase {
        case idle
        case selecting(AccessToken)
        case running
        case stopping
    }

    @Published private(set) var phase = Phase.idle
    @Published private(set) var message = ""
    @Published private(set) var display = DisplayState.hidden
    @Published var liveMode =
        LiveMode(
            rawValue: UserDefaults.standard.string(forKey: FactCheckMode.liveModeKey) ?? ""
        ) ?? .tap
    {
        didSet {
            UserDefaults.standard.set(liveMode.rawValue, forKey: Self.liveModeKey)
            connection?.switchMode(to: liveMode)
        }
    }

    private static let liveModeKey = "liveMode"

    private let session = CaptureSession()
    private let presenter = LiveActivityPresenter()
    private var connection: LiveConnection?
    private var pipeline: CapturePipeline?

    init() {
        session.onCancelled = { [weak self] in
            Task { @MainActor in
                if self?.isSelecting == true { await self?.stop() }
            }
        }
        session.onError = { [weak self] error in
            Task { @MainActor in
                self?.message = error.localizedDescription
                if self?.isSelecting == true { await self?.stop() }
            }
        }
        session.onStopped = { [weak self] _ in
            Task { @MainActor in
                if self?.isRunning == true { await self?.stop() }
            }
        }
        session.onFilter = { [weak self] filter in
            Task { @MainActor in await self?.startCapture(with: filter) }
        }
        NotificationCenter.default.addObserver(forName: .falsCheckRequested, object: nil, queue: .main) {
            [weak self] _ in
            Task { @MainActor in self?.requestCheck() }
        }
    }

    func requestCheck() {
        if isRunning, display == .hidden { connection?.requestCheck() }
    }

    var isOn: Bool {
        if case .idle = phase { false } else { true }
    }

    var isStopping: Bool {
        if case .stopping = phase { true } else { false }
    }

    private var isSelecting: Bool {
        if case .selecting = phase { true } else { false }
    }

    private var isRunning: Bool {
        if case .running = phase { true } else { false }
    }

    func toggle(accessToken: @escaping AccessToken) {
        switch phase {
        case .idle: start(accessToken: accessToken)
        case .selecting, .running: Task { await stop() }
        case .stopping: break
        }
    }

    private func start(accessToken: @escaping AccessToken) {
        message = ""
        do {
            try presenter.start()
            session.presentPicker()
            phase = .selecting(accessToken)
        } catch {
            message = error.localizedDescription
        }
    }

    func stop() async {
        if isSelecting || isRunning {
            phase = .stopping
            session.setOutputs(audio: nil, screen: nil)
            connection?.stop()
            connection = nil
            pipeline = nil
            await session.stop()
            await presenter.stop()
            display = .hidden
            phase = .idle
        }
    }

    private func show(_ state: DisplayState) async {
        display = state.continuing(from: display)
        await presenter.update(display)
    }

    private func startCapture(with filter: SCContentFilter) async {
        if case .selecting(let accessToken) = phase {
            do {
                let connection = try LiveConnection(mode: liveMode, accessToken: accessToken)
                connection.onDisplayState = { [weak self] state in
                    Task { @MainActor in await self?.show(state) }
                }
                let pipeline = CapturePipeline(connection: connection) { [weak self] error in
                    Task { @MainActor in
                        self?.message = error.localizedDescription
                        await self?.stop()
                    }
                }
                connection.start()
                self.connection = connection
                self.pipeline = pipeline
                session.setOutputs(
                    audio: { buffer, milliseconds in pipeline.audio(buffer, milliseconds: milliseconds) },
                    screen: { buffer, milliseconds in pipeline.screen(buffer, milliseconds: milliseconds) }
                )
                try await session.startCapture(with: filter)
                if connection === self.connection { phase = .running }
            } catch {
                message = error.localizedDescription
                await stop()
            }
        }
    }
}

enum Tab: Hashable {
    case live, studio, history
}

@main
struct FalsApp: App {
    @StateObject private var auth = AuthModel()
    @StateObject private var mode = FactCheckMode()

    var body: some Scene {
        WindowGroup {
            RootView(auth: auth, mode: mode)
        }
    }
}

private struct RootView: View {
    @ObservedObject var auth: AuthModel
    @ObservedObject var mode: FactCheckMode
    @Environment(\.openURL) private var openURL
    @State private var tab = Tab.live

    var body: some View {
        Group {
            if auth.session == nil {
                SignInView(auth: auth)
            } else {
                TabView(selection: $tab) {
                    LiveView(auth: auth, mode: mode)
                        .tabItem { tabIcon("dot.radiowaves.left.and.right", label: "En directe") }
                        .tag(Tab.live)
                    StudioView(auth: auth)
                        .tabItem { tabIcon("mic", label: "Studio") }
                        .tag(Tab.studio)
                    HistoryView(auth: auth)
                        .tabItem { tabIcon("clock.arrow.circlepath", label: "Historial") }
                        .tag(Tab.history)
                }
                .tint(Brand.ampolla)
            }
        }
        .onOpenURL { url in
            if url == DisplayState.historyURL { tab = .history } else { openURL(url) }
        }
        .onChange(of: auth.session == nil) { _, isSignedOut in
            if isSignedOut { Task { await mode.stop() } }
        }
    }

    private func tabIcon(_ systemName: String, label: String) -> some View {
        Image(systemName: systemName).accessibilityLabel(label)
    }
}
