import ActivityKit
import SwiftUI
import WidgetKit

@main
struct FalsWidget: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: FactCheckActivityAttributes.self) { context in
            ActivityBody(state: context.state)
                .padding(16)
                .activityBackgroundTint(.black.opacity(0.85))
                .activitySystemActionForegroundColor(.white)
                .widgetURL(historyURL(for: context.state))
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.bottom) {
                    IslandBody(state: context.state)
                }
            } compactLeading: {
                LiveIndicator(state: context.state)
            } compactTrailing: {
                EmptyView()
            } minimal: {
                LiveIndicator(state: context.state)
            }
            .widgetURL(historyURL(for: context.state))
            .keylineTint(keyline(for: context.state))
        }
    }

    private func historyURL(for state: DisplayState) -> URL? {
        if case .verdict = state { DisplayState.historyURL } else { nil }
    }

    private func keyline(for state: DisplayState) -> Color {
        switch state {
        case .verdict(let verdict, _, _, _): verdict.videoColor
        default: .white
        }
    }
}

private struct ActivityBody: View {
    let state: DisplayState

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            switch state {
            case .hidden:
                Button(intent: CheckIntent()) { FalcPill(state: state) }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Comprova")
            case .listening:
                FalcPill(state: state)
            case .verdict(let verdict, let claim, let reason, let sources):
                FalcPill(state: state)
                VerdictExplanation(verdict: verdict, claim: claim, reason: reason, sources: sources)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

private struct IslandBody: View {
    let state: DisplayState

    var body: some View {
        switch state {
        case .verdict(let verdict, let claim, let reason, _):
            VStack(alignment: .leading, spacing: 4) {
                HStack(spacing: 4) {
                    ForEach([Verdict.red, .amber, .green], id: \.self) { light in
                        PixelLight(color: light == verdict ? light.videoColor : Brand.pixelOff, size: 12)
                    }
                    Text(verdict.label.uppercased())
                        .font(.system(size: 12, weight: .bold))
                        .tracking(1.2)
                        .foregroundStyle(verdict.videoColor)
                        .padding(.leading, 6)
                }
                Text(claim).font(.system(size: 15, weight: .bold)).foregroundStyle(.white).lineLimit(1)
                Text(reason).font(.system(size: 13)).foregroundStyle(.white.opacity(0.8)).lineLimit(2)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .accessibilityElement(children: .combine)
        default:
            ActivityBody(state: state)
        }
    }
}
