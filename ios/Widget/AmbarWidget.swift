import ActivityKit
import SwiftUI
import WidgetKit

extension Color {
    static let fals = Color(red: 0xE5 / 255, green: 0x48 / 255, blue: 0x4D / 255)
    static let enganyos = Color(red: 0xF0 / 255, green: 0xA2 / 255, blue: 0x3B / 255)
    static let cert = Color(red: 0x35 / 255, green: 0xB3 / 255, blue: 0x7E / 255)
    static let ampolla = Color(red: 0x17 / 255, green: 0x3F / 255, blue: 0x33 / 255)
    static let ampolla3 = Color(red: 0x0E / 255, green: 0x2A / 255, blue: 0x21 / 255)
    static let paper = Color(red: 0xF6 / 255, green: 0xF5 / 255, blue: 0xF1 / 255)
}

@main
struct AmbarWidget: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: FactCheckActivityAttributes.self) { context in
            bannerContent(for: context.state)
                .padding(12)
                .overlay {
                    if case .verdict(let verdict, _, _) = context.state {
                        RoundedRectangle(cornerRadius: 8)
                            .stroke(verdict.color, lineWidth: 2)
                    }
                }
                .activityBackgroundTint(Color.ampolla3)
                .activitySystemActionForegroundColor(.white)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    HStack(spacing: 6) {
                        StateIndicator(state: context.state)
                        Text("falç").font(.headline.bold())
                    }
                }
                DynamicIslandExpandedRegion(.trailing) {
                    switch context.state {
                    case .verdict(let verdict, _, _):
                        Text(verdict.label).font(.caption.bold()).foregroundStyle(verdict.color)
                    case .listening:
                        Text("ESCOLTANT").font(.caption.bold()).foregroundStyle(.white)
                    case .hidden:
                        EmptyView()
                    }
                }
                DynamicIslandExpandedRegion(.bottom) {
                    details(for: context.state)
                }
            } compactLeading: {
                StateIndicator(state: context.state)
            } compactTrailing: {
                if case .verdict(let verdict, _, _) = context.state {
                    Text(verdict.label).font(.caption2.bold()).foregroundStyle(verdict.color)
                }
            } minimal: {
                StateIndicator(state: context.state)
            }
        }
    }

    @ViewBuilder
    private func bannerContent(for state: DisplayState) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                StateIndicator(state: state)
                Text("falç").font(.headline.bold())
            }
            details(for: state)
        }
    }

    @ViewBuilder
    private func details(for state: DisplayState) -> some View {
        switch state {
        case .verdict(let verdict, let claim, let reason):
            VStack(alignment: .leading, spacing: 4) {
                Text(verdict.title).font(.headline)
                Text(claim).font(.subheadline).lineLimit(2)
                Text(reason).font(.caption).foregroundStyle(.secondary).lineLimit(2)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        case .listening:
            Text("Escoltant…")
        case .hidden:
            Text("Mode de verificació actiu")
        }
    }
}

private struct StateIndicator: View {
    let state: DisplayState

    var body: some View {
        switch state {
        case .hidden:
            Circle().stroke(.secondary, lineWidth: 1.5).frame(width: 10, height: 10)
        case .listening:
            Circle().fill(.white).frame(width: 10, height: 10)
        case .verdict(let verdict, _, _):
            Circle().fill(verdict.color).frame(width: 10, height: 10)
                .accessibilityLabel(verdict.label)
        }
    }
}

extension Verdict {
    fileprivate var color: Color {
        switch self {
        case .green: .cert
        case .amber: .enganyos
        case .red: .fals
        }
    }
}
