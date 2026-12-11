import ActivityKit
import SwiftUI
import WidgetKit

@main
struct AmbarWidget: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: FactCheckActivityAttributes.self) { context in
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    VerdictDot(verdict: context.state.verdict)
                    Text(context.state.verdict.label).font(.caption.bold())
                }
                VerdictDetails(context: context)
            }
            .padding()
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    VerdictDot(verdict: context.state.verdict)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    Text(context.state.verdict.label).font(.caption.bold())
                }
                DynamicIslandExpandedRegion(.bottom) {
                    VerdictDetails(context: context)
                }
            } compactLeading: {
                VerdictDot(verdict: context.state.verdict)
            } compactTrailing: {
                EmptyView()
            } minimal: {
                VerdictDot(verdict: context.state.verdict)
            }
        }
    }
}

private struct VerdictDot: View {
    let verdict: Verdict

    var body: some View {
        Circle().fill(color).frame(width: 10, height: 10)
            .accessibilityLabel(verdict.label)
    }

    private var color: Color {
        switch verdict {
        case .green: .green
        case .amber: .orange
        case .red: .red
        }
    }
}

private struct VerdictDetails: View {
    let context: ActivityViewContext<FactCheckActivityAttributes>

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(context.state.claim).font(.headline).lineLimit(2)
            Text(context.isStale ? "Esperant el següent fragment." : context.state.reason)
                .font(.caption)
                .lineLimit(2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
