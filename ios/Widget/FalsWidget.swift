import ActivityKit
import SwiftUI
import WidgetKit

@main
struct FalsWidget: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: FactCheckActivityAttributes.self) { context in
            VerdictCard(state: context.state)
                .padding(16)
                .activityBackgroundTint(.black.opacity(0.85))
                .activitySystemActionForegroundColor(.white)
                .widgetURL(context.state.sourceURL)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.bottom) {
                    VerdictCard(state: context.state)
                }
            } compactLeading: {
                LiveIndicator(state: context.state)
            } compactTrailing: {
                EmptyView()
            } minimal: {
                LiveIndicator(state: context.state)
            }
            .widgetURL(context.state.sourceURL)
            .keylineTint(keyline(for: context.state))
        }
    }

    private func keyline(for state: DisplayState) -> Color {
        switch state {
        case .verdict(let verdict, _, _): verdict.videoColor
        default: .white
        }
    }
}

private struct VerdictCard: View {
    let state: DisplayState

    var body: some View {
        switch state {
        case .verdict(let verdict, let reason, let sources):
            HStack(alignment: .top, spacing: 10) {
                VerdictBadge(verdict: verdict, color: verdict.videoColor, size: 20)
                VStack(alignment: .leading, spacing: 6) {
                    Text(reason).font(.subheadline.bold()).foregroundStyle(.white).lineLimit(3)
                    if let source = sources.first {
                        Label(source.title, systemImage: "arrow.up.right.square")
                            .font(.caption)
                            .foregroundStyle(.white.opacity(0.7))
                            .lineLimit(1)
                    }
                }
                Spacer(minLength: 0)
            }
            .accessibilityElement(children: .combine)
        default:
            HStack {
                LiveIndicator(state: state)
                Spacer()
            }
        }
    }
}
