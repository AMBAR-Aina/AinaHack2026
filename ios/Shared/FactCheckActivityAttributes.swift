import ActivityKit

enum Verdict: String, Codable, Hashable {
    case green, amber, red

    var severity: Int {
        switch self {
        case .green: 0
        case .amber: 1
        case .red: 2
        }
    }

    var label: String {
        switch self {
        case .green: "Confirmat"
        case .amber: "No concloent"
        case .red: "Contradit"
        }
    }
}

struct FactCheckActivityAttributes: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        let verdict: Verdict
        let claim: String
        let reason: String
    }
}
