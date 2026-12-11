import ActivityKit
import Combine
import CoreMedia
import Foundation
@preconcurrency import ScreenCaptureKit

@MainActor
final class CaptureManager: NSObject, ObservableObject, SCContentSharingPickerObserver, SCStreamDelegate, SCStreamOutput {
    enum Phase {
        case idle, selecting, starting, running, stopping
    }

    @Published private(set) var phase = Phase.idle
    @Published private(set) var message = ""

    private let picker = SCContentSharingPicker.shared
    private let sampleRate = 24_000
    private let channelCount = 1
    private let chunkDuration = CMTime(seconds: 10, preferredTimescale: 600)
    private var activity: Activity<FactCheckActivityAttributes>?
    private var stream: SCStream?
    private var chunk: AudioChunk?
    private var pendingUpload: URL?
    private var upload: Task<Void, Never>?

    func start() {
        guard phase == .idle else { return }
        message = ""
        do {
            _ = try FactCheckClient()
            activity = try Activity.request(
                attributes: FactCheckActivityAttributes(),
                content: ActivityContent(
                    state: .init(verdict: .amber, claim: "Mode de verificació", reason: "Esperant àudio compartit."),
                    staleDate: nil
                ),
                pushType: nil
            )
            var configuration = SCContentSharingPickerConfiguration()
            configuration.showsMicrophoneControl = false
            configuration.showsCameraControl = false
            picker.defaultConfiguration = configuration
            picker.add(self)
            picker.isActive = true
            phase = .selecting
            picker.present()
        } catch {
            message = error.localizedDescription
        }
    }

    func stop(streamAlreadyStopped: Bool = false) async {
        guard phase != .idle, phase != .stopping else { return }
        phase = .stopping
        let previousStream = stream
        stream = nil
        upload?.cancel()
        upload = nil
        if let pendingUpload { removeRecording(at: pendingUpload) }
        pendingUpload = nil
        if let chunk {
            do { try chunk.discard() }
            catch { message = error.localizedDescription }
        }
        chunk = nil
        if let previousStream, !streamAlreadyStopped {
            do { try await previousStream.stopCapture() }
            catch { message = error.localizedDescription }
        }
        picker.remove(self)
        picker.isActive = false
        if let activity { await activity.end(nil, dismissalPolicy: .immediate) }
        activity = nil
        phase = .idle
    }

    private func startCapture(with filter: SCContentFilter) async {
        guard phase == .selecting else { return }
        phase = .starting
        let configuration = SCStreamConfiguration()
        configuration.width = 160
        configuration.height = 90
        configuration.minimumFrameInterval = CMTime(value: 1, timescale: 1)
        configuration.capturesAudio = true
        configuration.captureMicrophone = false
        configuration.excludesCurrentProcessAudio = true
        configuration.sampleRate = sampleRate
        configuration.channelCount = channelCount
        let source = SCStream(filter: filter, configuration: configuration, delegate: self)
        stream = source
        do {
            try source.addStreamOutput(self, type: .screen, sampleHandlerQueue: .main)
            try source.addStreamOutput(self, type: .audio, sampleHandlerQueue: .main)
            try await source.startCapture()
            if stream === source { phase = .running }
        } catch {
            if stream === source {
                message = error.localizedDescription
                await stop(streamAlreadyStopped: true)
            }
        }
    }

    private func receive(_ buffer: CMSampleBuffer, from source: SCStream) {
        guard phase == .running, stream === source, buffer.isValid, buffer.numSamples > 0 else { return }
        let timestamp = buffer.presentationTimeStamp
        do {
            if let previous = chunk, CMTimeCompare(CMTimeSubtract(timestamp, previous.start), chunkDuration) >= 0 {
                chunk = nil
                Task { await finish(previous, from: source) }
            }
            if chunk == nil {
                chunk = try AudioChunk(start: timestamp, sampleRate: sampleRate, channelCount: channelCount)
            }
            try chunk?.append(buffer)
        } catch {
            message = error.localizedDescription
            Task { await stop() }
        }
    }

    private func finish(_ chunk: AudioChunk, from source: SCStream) async {
        do {
            try await chunk.finish()
            if stream === source {
                if let pendingUpload { removeRecording(at: pendingUpload) }
                pendingUpload = chunk.url
                if upload == nil { upload = Task { await uploadChunks(from: source) } }
            } else {
                removeRecording(at: chunk.url)
            }
        } catch {
            removeRecording(at: chunk.url)
            if stream === source { message = error.localizedDescription }
        }
    }

    private func uploadChunks(from source: SCStream) async {
        while stream === source, let audio = pendingUpload {
            pendingUpload = nil
            do {
                let result = try await FactCheckClient().check(audio: audio)
                if stream === source {
                    message = ""
                    await updateActivity(with: result)
                }
            } catch {
                if stream === source { message = error.localizedDescription }
            }
            removeRecording(at: audio)
        }
        if stream === source { upload = nil }
    }

    private func updateActivity(with result: FactCheckClient.FactCheck) async {
        let worst = result.claims.max { $0.verdict.severity < $1.verdict.severity }
        let state = FactCheckActivityAttributes.ContentState(
            verdict: worst?.verdict ?? .amber,
            claim: worst.map { String($0.text.prefix(240)) } ?? "Cap afirmació verificable",
            reason: worst.map { String($0.reason.prefix(400)) } ?? "No s'han detectat afirmacions en aquest fragment."
        )
        await activity?.update(ActivityContent(state: state, staleDate: Date().addingTimeInterval(45)))
    }

    private func removeRecording(at url: URL) {
        do { try FileManager.default.removeItemIfPresent(at: url) }
        catch { message = error.localizedDescription }
    }

    nonisolated func contentSharingPicker(
        _ picker: SCContentSharingPicker, didUpdateWith filter: SCContentFilter, for stream: SCStream?
    ) {
        Task { await startCapture(with: filter) }
    }

    nonisolated func contentSharingPicker(_ picker: SCContentSharingPicker, didCancelFor stream: SCStream?) {
        Task { @MainActor in
            if phase == .selecting { await stop() }
        }
    }

    nonisolated func contentSharingPickerStartDidFailWithError(_ error: Error) {
        Task { @MainActor in
            if phase == .selecting {
                message = error.localizedDescription
                await stop()
            }
        }
    }

    nonisolated func stream(_ stream: SCStream, didStopWithError error: Error) {
        Task { @MainActor in
            if self.stream === stream {
                message = error.localizedDescription
                await stop(streamAlreadyStopped: true)
            }
        }
    }

    nonisolated func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        if type == .audio {
            MainActor.assumeIsolated { receive(sampleBuffer, from: stream) }
        }
    }
}
