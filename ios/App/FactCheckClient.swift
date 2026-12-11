import Foundation

struct FactCheckClient {
    struct FactCheck: Decodable {
        struct Claim: Decodable {
            struct EvidenceLink: Decodable {
                let title: String
                let url: URL
            }

            let text: String
            let verdict: Verdict
            let reason: String
            let suggestedRewrite: String
            let sources: [EvidenceLink]
        }

        let claims: [Claim]
    }

    enum ClientError: LocalizedError {
        case missingServer, invalidResponse, serverStatus(Int)

        var errorDescription: String? {
            switch self {
            case .missingServer: "Configura API_BASE_URL a Xcode."
            case .invalidResponse: "La resposta del servidor no és vàlida."
            case .serverStatus(let status): "El servidor ha respost amb un error (\(status))."
            }
        }
    }

    private let endpoint: URL

    init() throws {
        guard let value = Bundle.main.object(forInfoDictionaryKey: "API_BASE_URL") as? String,
              let url = URL(string: value),
              let scheme = url.scheme, ["http", "https"].contains(scheme),
              url.host != nil else { throw ClientError.missingServer }
        endpoint = url.appending(path: "v1/fact-checks/audio")
    }

    func check(audio: URL) async throws -> FactCheck {
        let boundary = UUID().uuidString
        var request = URLRequest(url: endpoint, timeoutInterval: 100)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        var body = Data("--\(boundary)\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"capture.m4a\"\r\nContent-Type: audio/mp4\r\n\r\n".utf8)
        body.append(try Data(contentsOf: audio))
        body.append(Data("\r\n--\(boundary)--\r\n".utf8))
        request.httpBody = body

        let (data, response) = try await URLSession.shared.data(for: request)
        guard let response = response as? HTTPURLResponse else { throw ClientError.invalidResponse }
        guard (200..<300).contains(response.statusCode) else { throw ClientError.serverStatus(response.statusCode) }
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try decoder.decode(FactCheck.self, from: data)
    }
}
