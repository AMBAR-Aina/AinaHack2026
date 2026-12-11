import ActivityKit
import Foundation

enum Verdict: String, Codable, Hashable {
    case green, amber, red

    var label: String {
        switch self {
        case .green: "Cert"
        case .amber: "Enganyós"
        case .red: "Fals"
        }
    }

    var severity: Int {
        switch self {
        case .green: 0
        case .amber: 1
        case .red: 2
        }
    }
}

struct Source: Codable, Hashable {
    let title: String
    let url: URL
}

struct SourceWire: Decodable {
    let title: String
    let url: String
}

extension [SourceWire] {
    var webSources: [Source] {
        compactMap { wire in
            URL(string: wire.url).flatMap { url in
                ["http", "https"].contains(url.scheme) && url.host() != nil
                    ? Source(title: wire.title, url: url) : nil
            }
        }
    }
}

enum DisplayState: Codable, Hashable {
    case hidden
    case listening(since: Date)
    case verdict(Verdict, reason: String, sources: [Source])

    static let listeningLoopSeconds: TimeInterval = 4

    func continuing(from previous: DisplayState) -> DisplayState {
        switch (self, previous) {
        case (.listening(let now), .listening(let since)):
            now.timeIntervalSince(since) < Self.listeningLoopSeconds ? previous : self
        default: self
        }
    }

    var interruptsViewer: Bool {
        switch self {
        case .verdict(.red, _, _), .verdict(.amber, _, _): true
        default: false
        }
    }

    var sourceURL: URL? {
        switch self {
        case .verdict(_, _, let sources): sources.first?.url
        default: nil
        }
    }
}

struct FactCheckActivityAttributes: ActivityAttributes {
    typealias ContentState = DisplayState
}
