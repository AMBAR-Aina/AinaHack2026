import Foundation

struct Claim: Decodable, Hashable {
    let text: String
    let verdict: Verdict
    let reason: String
    let sources: [Source]

    enum CodingKeys: String, CodingKey {
        case text, verdict, reason, sources
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        text = try container.decode(String.self, forKey: .text)
        verdict = try container.decode(Verdict.self, forKey: .verdict)
        reason = try container.decode(String.self, forKey: .reason)
        sources = try container.decode([SourceWire].self, forKey: .sources).webSources
    }
}

struct FactCheck: Decodable, Hashable {
    let claims: [Claim]
}

extension [Claim] {
    var mostSevere: Claim? {
        self.max { $0.verdict.severity < $1.verdict.severity }
    }
}
