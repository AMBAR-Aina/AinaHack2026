import CoreMedia
import Foundation
@preconcurrency import ScreenCaptureKit

final class CaptureSession: NSObject, SCContentSharingPickerObserver, SCStreamDelegate, SCStreamOutput {
    enum SessionError: LocalizedError {
        case captureFailed

        var errorDescription: String? { "No s'ha pogut iniciar la captura de pantalla." }
    }

    var onFilter: (@Sendable (SCContentFilter) -> Void)?
    var onCancelled: (@Sendable () -> Void)?
    var onError: (@Sendable (Error) -> Void)?
    var onStopped: (@Sendable (Error) -> Void)?
    private var onAudio: (@Sendable (CMSampleBuffer, UInt64) -> Void)?
    private var onScreen: (@Sendable (CMSampleBuffer, UInt64) -> Void)?

    private let picker = SCContentSharingPicker.shared
    private let queue = DispatchQueue(label: "ambar.capture")
    private var stream: SCStream?
    private var baseTime: CMTime?

    func setOutputs(
        audio: (@Sendable (CMSampleBuffer, UInt64) -> Void)?, screen: (@Sendable (CMSampleBuffer, UInt64) -> Void)?
    ) {
        queue.sync {
            onAudio = audio
            onScreen = screen
        }
    }

    func presentPicker() {
        var configuration = SCContentSharingPickerConfiguration()
        configuration.showsMicrophoneControl = false
        configuration.showsCameraControl = false
        picker.defaultConfiguration = configuration
        picker.add(self)
        picker.isActive = true
        picker.present()
    }

    func startCapture(with filter: SCContentFilter) async throws {
        let configuration = SCStreamConfiguration()
        configuration.width = 400
        configuration.height = 868
        configuration.capturesAudio = true
        configuration.excludesCurrentProcessAudio = true
        configuration.sampleRate = 16_000
        configuration.channelCount = 1
        let source = SCStream(filter: filter, configuration: configuration, delegate: self)
        try source.addStreamOutput(self, type: .screen, sampleHandlerQueue: queue)
        try source.addStreamOutput(self, type: .audio, sampleHandlerQueue: queue)
        stream = source
        queue.sync { baseTime = nil }
        do {
            try await source.startCapture()
        } catch {
            stream = nil
            throw error
        }
    }

    func stop() async {
        let previous = stream
        stream = nil
        queue.sync { baseTime = nil }
        if let previous { try? await previous.stopCapture() }
        picker.remove(self)
        picker.isActive = false
    }

    private func milliseconds(for buffer: CMSampleBuffer) -> UInt64 {
        let time = buffer.presentationTimeStamp
        if baseTime == nil { baseTime = time }
        let elapsed = CMTimeSubtract(time, baseTime ?? time).seconds
        return UInt64(max(0, elapsed * 1000).rounded())
    }

    nonisolated func contentSharingPicker(
        _ picker: SCContentSharingPicker, didUpdateWith filter: SCContentFilter, for stream: SCStream?
    ) {
        onFilter?(filter)
    }

    nonisolated func contentSharingPicker(_ picker: SCContentSharingPicker, didCancelFor stream: SCStream?) {
        onCancelled?()
    }

    nonisolated func contentSharingPickerStartDidFailWithError(_ error: Error) {
        onError?(error)
    }

    nonisolated func stream(_ stream: SCStream, didStopWithError error: Error) {
        onStopped?(error)
    }

    nonisolated func stream(
        _ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType
    ) {
        guard sampleBuffer.isValid, sampleBuffer.numSamples > 0 else { return }
        let milliseconds = milliseconds(for: sampleBuffer)
        switch type {
        case .audio: onAudio?(sampleBuffer, milliseconds)
        case .screen: onScreen?(sampleBuffer, milliseconds)
        default: break
        }
    }
}
