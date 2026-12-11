import ActivityKit

enum Verdict: String, Codable, Hashable {
    case green, amber, red

    var label: String {
        switch self {
        case .green: "CERT"
        case .amber: "ENGANYÓS"
        case .red: "FALS"
        }
    }

    var title: String {
        switch self {
        case .green: "Pots creure-t'ho · Cert"
        case .amber: "Compte · Enganyós"
        case .red: "No t'ho creguis · Fals"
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
