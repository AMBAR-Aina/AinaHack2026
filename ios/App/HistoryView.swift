import SwiftUI

struct HistoryEntry: Identifiable, Hashable {
    let id: String
    let date: Date
    let said: String
    let claim: Claim

    init?(_ check: StoredFactCheck) {
        if let claim = check.claims.mostSevere {
            id = check.id
            date = check.createdAt
            said = Self.summary(check.inputText)
            self.claim = claim
        } else {
            return nil
        }
    }

    private static func summary(_ text: String) -> String {
        let flattened = text.split(whereSeparator: \.isNewline).joined(separator: " ")
        return flattened.count > summaryLength ? "\(flattened.prefix(summaryLength))…" : flattened
    }

    private static let summaryLength = 100
}

@MainActor
final class HistoryModel: ObservableObject {
    @Published private(set) var entries: [HistoryEntry] = []
    @Published private(set) var message = ""

    func load(accessToken: () async throws -> String) async {
        do {
            entries = try await APIClient().history(accessToken: try await accessToken())
                .compactMap(HistoryEntry.init)
            message = ""
        } catch {
            message = error.localizedDescription
        }
    }
}

struct HistoryView: View {
    @ObservedObject var auth: AuthModel
    @StateObject private var model = HistoryModel()

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 12) {
                Button(action: auth.signOut) {
                    Image(systemName: "rectangle.portrait.and.arrow.right")
                        .font(.system(size: 18))
                        .foregroundStyle(Brand.grey)
                        .frame(width: 44, height: 44)
                }
                .frame(maxWidth: .infinity, alignment: .trailing)
                .accessibilityLabel("Surt")
                .accessibilityIdentifier("sign_out")
                if !model.entries.isEmpty {
                    VerdictTally(verdicts: model.entries.map(\.claim.verdict), numberSize: 32)
                        .padding(.horizontal, 4)
                        .padding(.bottom, 12)
                }
                if !model.message.isEmpty {
                    Text(model.message).font(.footnote).foregroundStyle(Brand.grey)
                }
                ForEach(model.entries) { entry in
                    HistoryCard(entry: entry)
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 24)
        }
        .background(Brand.paper.ignoresSafeArea())
        .onAppear { Task { await model.load { try await auth.validAccessToken() } } }
        .refreshable { await model.load { try await auth.validAccessToken() } }
    }
}

private struct HistoryCard: View {
    let entry: HistoryEntry

    var body: some View {
        PaperCard {
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text(entry.date, format: .dateTime.day().month(.abbreviated).locale(Locale(identifier: "ca")))
                        .font(.system(size: 11, weight: .bold))
                        .tracking(1.2)
                        .textCase(.uppercase)
                        .foregroundStyle(Brand.grey)
                    Spacer()
                    VerdictBadge(verdict: entry.claim.verdict, color: entry.claim.verdict.lightColor, size: 18)
                }
                Text(entry.said).font(.system(size: 15)).foregroundStyle(Brand.ink)
                HStack(alignment: .top, spacing: 8) {
                    Image(systemName: "arrow.turn.down.right")
                        .font(.system(size: 12, weight: .bold))
                        .foregroundStyle(entry.claim.verdict.lightColor)
                        .padding(.top, 2)
                        .accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 6) {
                        Text(entry.claim.reason).font(.system(size: 13)).foregroundStyle(Brand.grey)
                        if let source = entry.claim.sources.first {
                            SourceLink(source: source)
                        }
                    }
                }
            }
        }
    }
}
