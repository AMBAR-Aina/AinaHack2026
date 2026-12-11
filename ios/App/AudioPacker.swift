import AVFoundation
import CoreMedia
import Foundation
import os

final class AudioPacker {
    enum PackerError: LocalizedError {
        case unsupportedFormat, missingBufferList

        var errorDescription: String? {
            switch self {
            case .unsupportedFormat: "El format d'àudio capturat no és compatible."
            case .missingBufferList: "El buffer d'àudio capturat no conté dades."
            }
        }
    }

    static let pieceBytes = 6_400

    private let logger = Logger(subsystem: "com.ainahack.ambar", category: "capture")
    private var converter: AVAudioConverter?
    private let outputFormat = AVAudioFormat(
        commonFormat: .pcmFormatInt16, sampleRate: 16_000, channels: 1, interleaved: true
    )!
    private var pending = Data()
    private var nextPieceMilliseconds: UInt64 = 0

    func pack(_ sampleBuffer: CMSampleBuffer, milliseconds: UInt64) throws -> [(Data, UInt64)] {
        let input = try pcmBuffer(from: sampleBuffer)
        if converter == nil {
            logger.notice(
                "SCK audio format: \(input.format.sampleRate) Hz, \(input.format.channelCount) ch, commonFormat=\(input.format.commonFormat.rawValue), interleaved=\(input.format.isInterleaved)"
            )
            converter = AVAudioConverter(from: input.format, to: outputFormat)
        }
        if pending.isEmpty { nextPieceMilliseconds = milliseconds }
        guard let converter else { throw PackerError.unsupportedFormat }

        let capacity = AVAudioFrameCount(ceil(Double(input.frameLength) * 16_000 / input.format.sampleRate)) + 1024
        guard let converted = AVAudioPCMBuffer(pcmFormat: outputFormat, frameCapacity: capacity) else {
            throw PackerError.unsupportedFormat
        }
        var consumed = false
        var conversionError: NSError?
        let status = converter.convert(to: converted, error: &conversionError) { _, status in
            if consumed {
                status.pointee = .noDataNow
                return nil
            }
            status.pointee = .haveData
            consumed = true
            return input
        }
        if let conversionError { throw conversionError }
        if status == .error { throw PackerError.unsupportedFormat }

        var pieces: [(Data, UInt64)] = []
        if let channel = converted.int16ChannelData {
            pending.append(UnsafeBufferPointer(start: channel[0], count: Int(converted.frameLength)))
        }
        while pending.count >= Self.pieceBytes {
            pieces.append((Data(pending.prefix(Self.pieceBytes)), nextPieceMilliseconds))
            pending = pending.dropFirst(Self.pieceBytes)
            nextPieceMilliseconds += 200
        }
        return pieces
    }

    private func pcmBuffer(from sampleBuffer: CMSampleBuffer) throws -> AVAudioPCMBuffer {
        var bufferListSize = 0
        var status = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sampleBuffer, bufferListSizeNeededOut: &bufferListSize, bufferListOut: nil,
            bufferListSize: 0, blockBufferAllocator: nil, blockBufferMemoryAllocator: nil,
            flags: 0, blockBufferOut: nil
        )
        guard status == noErr else { throw PackerError.missingBufferList }
        let raw = UnsafeMutableRawPointer.allocate(byteCount: bufferListSize, alignment: 8)
        var blockBuffer: CMBlockBuffer?
        status = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sampleBuffer, bufferListSizeNeededOut: nil,
            bufferListOut: raw.assumingMemoryBound(to: AudioBufferList.self),
            bufferListSize: bufferListSize, blockBufferAllocator: nil,
            blockBufferMemoryAllocator: nil, flags: 0, blockBufferOut: &blockBuffer
        )
        guard status == noErr, blockBuffer != nil else {
            raw.deallocate()
            throw PackerError.missingBufferList
        }
        guard let description = CMSampleBufferGetFormatDescription(sampleBuffer),
            let asbd = CMAudioFormatDescriptionGetStreamBasicDescription(description),
            let format = AVAudioFormat(streamDescription: asbd)
        else {
            raw.deallocate()
            throw PackerError.unsupportedFormat
        }
        let bufferList = raw.assumingMemoryBound(to: AudioBufferList.self)
        guard
            let pcm = AVAudioPCMBuffer(
                pcmFormat: format, bufferListNoCopy: bufferList,
                deallocator: { _ in
                    raw.deallocate()
                    withExtendedLifetime(blockBuffer) {}
                })
        else {
            raw.deallocate()
            throw PackerError.missingBufferList
        }
        return pcm
    }
}
