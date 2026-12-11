import AVFoundation
import Foundation

final class AudioChunk {
    enum WriterError: LocalizedError {
        case cannotEncode

        var errorDescription: String? { "No s'ha pogut preparar l'àudio capturat." }
    }

    let url: URL
    let start: CMTime

    private let writer: AVAssetWriter
    private let input: AVAssetWriterInput

    init(start: CMTime, sampleRate: Int, channelCount: Int) throws {
        let url = FileManager.default.temporaryDirectory.appending(path: "\(UUID().uuidString).m4a")
        let writer = try AVAssetWriter(outputURL: url, fileType: .m4a)
        let input = AVAssetWriterInput(mediaType: .audio, outputSettings: [
            AVFormatIDKey: kAudioFormatMPEG4AAC,
            AVSampleRateKey: sampleRate,
            AVNumberOfChannelsKey: channelCount,
            AVEncoderBitRateKey: 64_000,
        ])
        input.expectsMediaDataInRealTime = true
        guard writer.canAdd(input) else { throw WriterError.cannotEncode }
        writer.add(input)
        guard writer.startWriting() else {
            try FileManager.default.removeItemIfPresent(at: url)
            throw writer.error ?? WriterError.cannotEncode
        }
        writer.startSession(atSourceTime: start)
        self.url = url
        self.start = start
        self.writer = writer
        self.input = input
    }

    func append(_ buffer: CMSampleBuffer) throws {
        if writer.status == .failed { throw writer.error ?? WriterError.cannotEncode }
        if input.isReadyForMoreMediaData, !input.append(buffer) {
            throw writer.error ?? WriterError.cannotEncode
        }
    }

    func finish() async throws {
        input.markAsFinished()
        await writer.finishWriting()
        guard writer.status == .completed else { throw writer.error ?? WriterError.cannotEncode }
    }

    func discard() throws {
        writer.cancelWriting()
        try FileManager.default.removeItemIfPresent(at: url)
    }
}

extension FileManager {
    func removeItemIfPresent(at url: URL) throws {
        do {
            try removeItem(at: url)
        } catch let error as CocoaError where error.code == .fileNoSuchFile {
            return
        }
    }
}
