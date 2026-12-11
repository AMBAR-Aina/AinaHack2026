import AVFoundation
import Foundation

final class DraftRecorder: @unchecked Sendable {
    struct RecorderError: Error, LocalizedError {
        let detail: String
        var errorDescription: String? { detail }
    }

    private let engine = AVAudioEngine()
    private let queue = DispatchQueue(label: "DraftRecorder")
    private let onPhrase: @Sendable (Data) -> Void
    private let onFinished: @Sendable () -> Void
    private let onError: @Sendable (Error) -> Void
    private var phrase = Data()
    private var pendingSamples: [Int16] = []
    private var recentRms: [Double] = []
    private var speechSeconds: Float = 0
    private var trailingSilenceSeconds: Float = 0

    init(
        onPhrase: @escaping @Sendable (Data) -> Void,
        onFinished: @escaping @Sendable () -> Void,
        onError: @escaping @Sendable (Error) -> Void
    ) {
        self.onPhrase = onPhrase
        self.onFinished = onFinished
        self.onError = onError
    }

    func start() throws {
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.record)
        try session.setActive(true)
        let input = engine.inputNode
        let inputFormat = input.outputFormat(forBus: 0)
        guard
            let outputFormat = AVAudioFormat(
                commonFormat: .pcmFormatInt16,
                sampleRate: Self.sampleRateHertz,
                channels: 1,
                interleaved: false
            ), let converter = AVAudioConverter(from: inputFormat, to: outputFormat)
        else {
            throw RecorderError(detail: "No s'ha pogut configurar el micròfon.")
        }
        input.installTap(onBus: 0, bufferSize: Self.tapBufferFrames, format: inputFormat) { buffer, _ in
            self.queue.async { self.consume(buffer, converter: converter, outputFormat: outputFormat) }
        }
        try engine.start()
    }

    func stop() {
        queue.async {
            self.engine.inputNode.removeTap(onBus: 0)
            self.engine.stop()
            if !self.pendingSamples.isEmpty {
                self.processRead(self.pendingSamples)
                self.pendingSamples = []
            }
            self.finishPhrase()
            do {
                try AVAudioSession.sharedInstance().setActive(false)
            } catch {
                self.onError(error)
            }
            self.onFinished()
        }
    }

    private func consume(_ input: AVAudioPCMBuffer, converter: AVAudioConverter, outputFormat: AVAudioFormat) {
        let ratio = Self.sampleRateHertz / input.format.sampleRate
        let capacity = AVAudioFrameCount(Double(input.frameLength) * ratio) + 64
        guard let output = AVAudioPCMBuffer(pcmFormat: outputFormat, frameCapacity: capacity) else {
            onError(RecorderError(detail: "No s'ha pogut reservar memòria per al fragment d'àudio."))
            return
        }
        var consumed = false
        var conversionError: NSError?
        converter.convert(to: output, error: &conversionError) { _, status in
            if consumed {
                status.pointee = .noDataNow
                return nil
            }
            consumed = true
            status.pointee = .haveData
            return input
        }
        if let conversionError {
            onError(conversionError)
            return
        }
        guard let channel = output.int16ChannelData else {
            onError(RecorderError(detail: "El micròfon ha donat un fragment d'àudio buit."))
            return
        }
        let count = Int(output.frameLength)
        pendingSamples.append(contentsOf: UnsafeBufferPointer(start: channel[0], count: count))
        while pendingSamples.count >= Self.readSamples {
            processRead(Array(pendingSamples.prefix(Self.readSamples)))
            pendingSamples.removeFirst(Self.readSamples)
        }
    }

    private func processRead(_ samples: [Int16]) {
        let readSeconds = Float(samples.count) / Float(Self.sampleRateHertz)
        for sample in samples {
            var littleEndian = sample.littleEndian
            withUnsafeBytes(of: &littleEndian) { phrase.append(contentsOf: $0) }
        }
        let rms = rms(samples)
        recentRms.append(rms)
        if recentRms.count > Self.noiseFloorWindowReads { recentRms.removeFirst() }
        if rms >= max(Self.speechMinRms, (recentRms.min() ?? 0) * Self.speechToNoiseRatio) {
            speechSeconds += readSeconds
            trailingSilenceSeconds = 0
        } else {
            trailingSilenceSeconds += readSeconds
        }
        let phraseOver =
            speechSeconds >= Self.minPhraseSpeechSeconds
            && trailingSilenceSeconds >= Self.pauseSeconds
        if phraseOver || phrase.count >= Self.maxPhraseBytes {
            finishPhrase()
        }
    }

    private func finishPhrase() {
        if speechSeconds >= Self.minSpeechSeconds { onPhrase(wav(phrase)) }
        phrase = Data()
        speechSeconds = 0
        trailingSilenceSeconds = 0
    }

    private func rms(_ samples: [Int16]) -> Double {
        var sumOfSquares = 0.0
        for sample in samples { sumOfSquares += Double(sample) * Double(sample) }
        return (sumOfSquares / Double(max(samples.count, 1))).squareRoot()
    }

    private func wav(_ pcm: Data) -> Data {
        var data = Data(capacity: Self.wavHeaderBytes + pcm.count)
        data.append(contentsOf: "RIFF".utf8)
        data.append(littleEndian: UInt32(Self.wavHeaderBytes - 8 + pcm.count))
        data.append(contentsOf: "WAVEfmt ".utf8)
        data.append(littleEndian: UInt32(16))
        data.append(littleEndian: UInt16(1))
        data.append(littleEndian: UInt16(1))
        data.append(littleEndian: UInt32(Self.sampleRateHertz))
        data.append(littleEndian: UInt32(Self.sampleRateHertz) * UInt32(Self.bytesPerSample))
        data.append(littleEndian: UInt16(Self.bytesPerSample))
        data.append(littleEndian: UInt16(16))
        data.append(contentsOf: "data".utf8)
        data.append(littleEndian: UInt32(pcm.count))
        data.append(pcm)
        return data
    }

    private static let sampleRateHertz = 16_000.0
    private static let bytesPerSample = 2
    private static let wavHeaderBytes = 44
    private static let readsPerSecond = 10
    private static let readSamples = Int(sampleRateHertz) / readsPerSecond
    private static let tapBufferFrames: AVAudioFrameCount = 4_096
    private static let speechMinRms = 300.0
    private static let speechToNoiseRatio = 2.5
    private static let noiseFloorWindowReads = 3 * readsPerSecond
    private static let minPhraseSpeechSeconds = 2.0 as Float
    private static let minSpeechSeconds = 0.3 as Float
    private static let pauseSeconds = 0.7 as Float
    private static let maxPhraseBytes = 12 * Int(sampleRateHertz) * bytesPerSample
}

extension Data {
    fileprivate mutating func append(littleEndian value: UInt16) {
        var value = value.littleEndian
        append(contentsOf: Swift.withUnsafeBytes(of: &value) { Array($0) })
    }

    fileprivate mutating func append(littleEndian value: UInt32) {
        var value = value.littleEndian
        append(contentsOf: Swift.withUnsafeBytes(of: &value) { Array($0) })
    }
}
