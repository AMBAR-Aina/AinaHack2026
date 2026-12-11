import ActivityKit
import SwiftUI
import WidgetKit

@main
struct AmbarWidget: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: FactCheckActivityAttributes.self) { context in
            LockScreenView(state: context.state)
                .activityBackgroundTint(Brand.glass)
                .activitySystemActionForegroundColor(.white)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    FalcTag(state: context.state)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    Image(context.state.semaphoreAsset)
                        .resizable()
                        .scaledToFit()
                        .frame(height: 13)
                        .accessibilityHidden(true)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    VerdictDetails(state: context.state)
                }
            } compactLeading: {
                Image("SymbolOnDarkNoDot").resizable().scaledToFit().frame(height: 16)
                    .accessibilityLabel("Falç")
            } compactTrailing: {
                PixelLight(state: context.state).frame(width: 12, height: 12)
            } minimal: {
                PixelLight(state: context.state).frame(width: 12, height: 12)
            }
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

private struct LockScreenView: View {
    let state: DisplayState

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                FalcTag(state: state)
                Spacer()
                Text(status).font(.caption.weight(.semibold)).foregroundStyle(.white.opacity(0.7))
            }
            VerdictDetails(state: state)
        }
        .padding(16)
    }

    private var status: String {
        switch state {
        case .hidden: "Mode de verificació actiu"
        case .listening: "Escoltant…"
        case .verdict(let verdict, _, _): verdict.label.uppercased()
        }
    }
}

private struct VerdictDetails: View {
    let state: DisplayState

    var body: some View {
        switch state {
        case .verdict(let verdict, let claim, let reason):
            HStack(alignment: .top, spacing: 12) {
                TrafficLight(verdict: verdict)
                VStack(alignment: .leading, spacing: 4) {
                    Text(verdict.title).font(.subheadline.bold()).foregroundStyle(verdict.videoColor)
                    Text(claim).font(.headline).foregroundStyle(.white).lineLimit(2)
                    Text(reason).font(.caption).foregroundStyle(.white.opacity(0.85)).lineLimit(2)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .accessibilityElement(children: .combine)
        default:
            EmptyView()
        }
    }
}
