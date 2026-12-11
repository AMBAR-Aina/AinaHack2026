import Foundation

struct APIError: Error, LocalizedError {
    let status: Int
    let body: String
    var errorDescription: String? { "HTTP \(status): \(body)" }
}

struct AuthSession: Codable, Equatable {
    let accessToken: String
    let refreshToken: String
    let expiresAt: Date
}

struct StoredFactCheck: Decodable, Hashable, Identifiable {
    let id: String
    let inputText: String
    let createdAt: Date
    let claims: [Claim]
}

struct APIClient: Sendable {
    struct MissingServerError: Error, LocalizedError {
        var errorDescription: String? { "Configura API_URL a Xcode." }
    }

    private struct Credentials: Encodable {
        let email: String
        let password: String
    }

    private struct RefreshRequest: Encodable {
        let refreshToken: String
    }

    private struct TranscriptionResponse: Decodable {
        let text: String
    }

    private struct CheckRequest: Encodable {
        let text: String
        let fast: Bool
        let fastGate: Bool
    }

    private struct HistoryResponse: Decodable {
        let checks: [StoredFactCheck]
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

    func signIn(email: String, password: String) async throws -> AuthSession {
        try await send(json(path: "auth/sign-in", body: Credentials(email: email, password: password)))
    }

    func refresh(_ refreshToken: String) async throws -> AuthSession {
        try await send(json(path: "auth/refresh", body: RefreshRequest(refreshToken: refreshToken)))
    }

    func transcribe(wav: Data) async throws -> String {
        let boundary = "APIClient-\(UUID().uuidString)"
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
        let response: TranscriptionResponse = try await send(request)
        return response.text
    }

    func checkText(_ text: String, accessToken: String) async throws -> FactCheck {
        var request = try json(path: "fact-checks", body: CheckRequest(text: text, fast: true, fastGate: true))
        request.setValue("Bearer \(accessToken)", forHTTPHeaderField: "Authorization")
        return try await send(request)
    }

    func history(accessToken: String) async throws -> [StoredFactCheck] {
        var request = URLRequest(
            url: baseURL.appending(path: "fact-checks")
                .appending(queryItems: [URLQueryItem(name: "limit", value: String(Self.historyLimit))])
        )
        request.setValue("Bearer \(accessToken)", forHTTPHeaderField: "Authorization")
        let response: HistoryResponse = try await send(request)
        return response.checks
    }

    private func json(path: String, body: some Encodable) throws -> URLRequest {
        var request = URLRequest(url: baseURL.appendingPathComponent(path))
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        request.httpBody = try encoder.encode(body)
        return request
    }

    private func send<Response: Decodable>(_ request: URLRequest) async throws -> Response {
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw URLError(.badServerResponse) }
        if (200..<300).contains(http.statusCode) {
            return try Self.decoder.decode(Response.self, from: data)
        }
        throw APIError(status: http.statusCode, body: String(decoding: data, as: UTF8.self))
    }

    private static let decoder: JSONDecoder = {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        decoder.dateDecodingStrategy = .custom { decoder in
            let text = try decoder.singleValueContainer().decode(String.self)
            let withoutFraction = text.replacingOccurrences(
                of: #"\.\d+"#,
                with: "",
                options: .regularExpression
            )
            guard let date = ISO8601DateFormatter().date(from: withoutFraction) else {
                throw DecodingError.dataCorrupted(
                    .init(codingPath: decoder.codingPath, debugDescription: "Not an ISO 8601 date: \(text)")
                )
            }
            return date
        }
        return decoder
    }()

    private static let requestTimeoutSeconds = 60.0
    private static let historyLimit = 100
}
