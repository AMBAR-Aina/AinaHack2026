import ActivityKit

enum Verdict: String, Codable, Hashable {
    case green, amber, red

    var label: String {
        switch self {
        case .green: "Cert"
        case .amber: "Enganyós"
        case .red: "Fals"
        }
    }
}

enum DisplayState: Codable, Hashable {
    case hidden
    case listening
    case verdict(Verdict, claim: String, reason: String)
}

struct FactCheckActivityAttributes: ActivityAttributes {
    typealias ContentState = DisplayState
}
