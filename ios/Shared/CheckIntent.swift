import AppIntents
import Foundation

extension Notification.Name {
    static let falsCheckRequested = Notification.Name("FalsCheckRequested")
}

struct CheckIntent: LiveActivityIntent {
    static let title: LocalizedStringResource = "Comprova"

    func perform() async throws -> some IntentResult {
        await MainActor.run { NotificationCenter.default.post(name: .falsCheckRequested, object: nil) }
        return .result()
    }
}
