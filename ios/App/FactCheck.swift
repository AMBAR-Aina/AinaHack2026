import Foundation

struct Source: Decodable, Hashable {
    let title: String
    let url: URL
}

struct Claim: Decodable, Hashable {
    let text: String
    let verdict: Verdict
    let reason: String
    let suggestedRewrite: String
    let sources: [Source]

    enum CodingKeys: String, CodingKey {
        case text, verdict, reason, sources
        case suggestedRewrite = "suggested_rewrite"
    }
}

struct FactCheck: Decodable, Hashable {
    let claims: [Claim]
}
