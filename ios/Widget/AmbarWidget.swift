import ActivityKit
import SwiftUI
import WidgetKit

@main
struct AmbarWidget: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: FactCheckActivityAttributes.self) { context in
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    StateIndicator(state: context.state)
                    Text(label(for: context.state)).font(.caption.bold())
                }
                details(for: context.state)
            }
            .padding()
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    StateIndicator(state: context.state)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    Text(label(for: context.state)).font(.caption.bold())
                }
                DynamicIslandExpandedRegion(.bottom) {
                    details(for: context.state)
                }
            } compactLeading: {
                StateIndicator(state: context.state)
            } compactTrailing: {
                EmptyView()
            } minimal: {
                StateIndicator(state: context.state)
            }
        }
    }

    private func label(for state: DisplayState) -> String {
        switch state {
        case .hidden: "Mode de verificació actiu"
        case .listening: "Escoltant…"
        case .verdict(let verdict, _, _): verdict.label
        }
    }

    @ViewBuilder
    private func details(for state: DisplayState) -> some View {
        switch state {
        case .verdict(_, let claim, let reason):
            VStack(alignment: .leading, spacing: 4) {
                Text(claim).font(.headline).lineLimit(2)
                Text(reason).font(.caption).lineLimit(2)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        default:
            EmptyView()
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
            Circle().fill(.secondary).frame(width: 10, height: 10)
        case .verdict(let verdict, _, _):
            Circle().fill(color(for: verdict)).frame(width: 10, height: 10)
                .accessibilityLabel(verdict.label)
        }
    }

    private func color(for verdict: Verdict) -> Color {
        switch verdict {
        case .green: .green
        case .amber: .orange
        case .red: .red
        }
    }
}
