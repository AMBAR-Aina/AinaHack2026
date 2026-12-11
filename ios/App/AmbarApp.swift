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
    enum Phase {
        case idle, selecting, running, stopping
    }

    @Published private(set) var phase = Phase.idle
    @Published private(set) var message = ""

    private let session = CaptureSession()
    private let presenter = LiveActivityPresenter()
    private var connection: LiveConnection?
    private var pipeline: CapturePipeline?

    init() {
        session.onCancelled = { [weak self] in
            Task { @MainActor in
                if self?.phase == .selecting { await self?.stop() }
            }
        }
        session.onError = { [weak self] error in
            Task { @MainActor in
                self?.message = error.localizedDescription
                if self?.phase == .selecting { await self?.stop() }
            }
        }
        session.onStopped = { [weak self] error in
            Task { @MainActor in
                guard self?.phase == .running else { return }
                self?.message = error.localizedDescription
                await self?.stop()
            }
        }
        session.onFilter = { [weak self] filter in
            Task { @MainActor in await self?.startCapture(with: filter) }
        }
    }

    func start() {
        guard phase == .idle else { return }
        message = ""
        do {
            _ = try LiveConnection()
            try presenter.start()
            session.presentPicker()
            phase = .selecting
        } catch {
            message = error.localizedDescription
        }
    }

    func stop() async {
        guard phase != .idle, phase != .stopping else { return }
        phase = .stopping
        session.setOutputs(audio: nil, screen: nil)
        connection?.stop()
        connection = nil
        pipeline = nil
        await session.stop()
        await presenter.stop()
        phase = .idle
    }

    private func startCapture(with filter: SCContentFilter) async {
        guard phase == .selecting else { return }
        do {
            let connection = try LiveConnection()
            connection.onDisplayState = { [weak self] state in
                Task { @MainActor in await self?.presenter.update(state) }
            }
            connection.onError = { [weak self] error in
                Task { @MainActor in self?.message = error.localizedDescription }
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

@main
struct AmbarApp: App {
    @StateObject private var mode = FactCheckMode()

    var body: some Scene {
        WindowGroup {
            VStack(alignment: .leading, spacing: 16) {
                Text("Falç").font(.largeTitle.bold())
                Text("Mode de verificació").font(.title2)
                Text(
                    "S'envien l'àudio i captures de pantalla al servidor de verificació; no es desen. Pots aturar la captura en qualsevol moment."
                )
                .foregroundStyle(.secondary)
                Button(mode.phase == .idle ? "Inicia la verificació" : "Atura la verificació") {
                    if mode.phase == .idle {
                        mode.start()
                    } else {
                        Task { await mode.stop() }
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(mode.phase == .selecting || mode.phase == .stopping)
                if !mode.message.isEmpty {
                    Text(mode.message).foregroundStyle(.red)
                }
            }
            .padding(24)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}
