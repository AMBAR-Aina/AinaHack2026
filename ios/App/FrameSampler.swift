import CoreImage
import CoreMedia
import Foundation

final class FrameSampler {
    enum SamplerError: LocalizedError {
        case missingImage, cannotEncode

        var errorDescription: String? {
            switch self {
            case .missingImage: "El fotograma capturat no conté imatge."
            case .cannotEncode: "No s'ha pogut codificar el fotograma."
            }
        }
    }

    private let context = CIContext()
    private let colorSpace = CGColorSpace(name: CGColorSpace.sRGB)!
    private var lastKeptMilliseconds: UInt64 = 0
    private var hasKeptFrame = false

    func sample(_ sampleBuffer: CMSampleBuffer, milliseconds: UInt64) throws -> Data? {
        if hasKeptFrame, milliseconds - lastKeptMilliseconds < 1_000 { return nil }
        guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else {
            throw SamplerError.missingImage
        }
        let image = CIImage(cvPixelBuffer: pixelBuffer)
        guard
            let jpeg = context.jpegRepresentation(
                of: image, colorSpace: colorSpace,
                options: [
                    CIImageRepresentationOption(rawValue: kCGImageDestinationLossyCompressionQuality as String): 0.6
                ]
            )
        else { throw SamplerError.cannotEncode }
        lastKeptMilliseconds = milliseconds
        hasKeptFrame = true
        return jpeg
    }
}
