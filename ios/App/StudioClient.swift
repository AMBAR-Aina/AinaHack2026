import Foundation

struct StudioHTTPError: Error, LocalizedError {
    let status: Int
    let body: String
    var errorDescription: String? { "HTTP \(status): \(body)" }
}

struct StudioClient: Sendable {
    struct MissingServerError: Error, LocalizedError {
        var errorDescription: String? { "Configura API_URL a Xcode." }
    }

    private struct TranscriptionResponse: Decodable {
        let text: String
    }

    private struct CheckRequest: Encodable {
        let text: String
        let fast: Bool
        let fastGate: Bool

        enum CodingKeys: String, CodingKey {
            case text, fast
            case fastGate = "fast_gate"
        }
    }

    private let session: URLSession
    private let baseURL: URL

    init() throws {
        guard let value = Bundle.main.object(forInfoDictionaryKey: "API_URL") as? String,
            let url = URL(string: value)
        else { throw MissingServerError() }
        baseURL = url
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = Self.requestTimeoutSeconds
        configuration.timeoutIntervalForResource = Self.requestTimeoutSeconds
        session = URLSession(configuration: configuration)
    }

    func transcribe(wav: Data) async throws -> String {
        let boundary = "StudioClient-\(UUID().uuidString)"
        var body = Data()
        body.append(contentsOf: "--\(boundary)\r\n".utf8)
        body.append(
            contentsOf: "Content-Disposition: form-data; name=\"audio\"; filename=\"phrase.wav\"\r\n".utf8
        )
        body.append(contentsOf: "Content-Type: audio/wav\r\n\r\n".utf8)
        body.append(wav)
        body.append(contentsOf: "\r\n--\(boundary)--\r\n".utf8)
        var request = URLRequest(url: baseURL.appendingPathComponent("transcriptions"))
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        request.httpBody = body
        return try JSONDecoder().decode(TranscriptionResponse.self, from: try await post(request)).text
    }

    func checkText(text: String) async throws -> FactCheck {
        var request = URLRequest(url: baseURL.appendingPathComponent("fact-checks"))
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(CheckRequest(text: text, fast: true, fastGate: true))
        return try JSONDecoder().decode(FactCheck.self, from: try await post(request))
    }

    private func post(_ request: URLRequest) async throws -> Data {
        let (data, response) = try await session.data(for: request)
        let http = response as? HTTPURLResponse
        let body = String(decoding: data, as: UTF8.self)
        if let http, (200..<300).contains(http.statusCode) {
            return data
        }
        throw StudioHTTPError(status: http?.statusCode ?? -1, body: body)
    }

    private static let requestTimeoutSeconds = 60.0
}
