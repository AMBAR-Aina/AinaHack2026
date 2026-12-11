import SwiftUI

struct LiveIndicator: View {
    let state: DisplayState

    var body: some View {
        switch state {
        case .hidden:
            Image("PixelLight-escoltant")
                .resizable()
                .scaledToFit()
                .frame(width: 14, height: 14)
                .opacity(0.3)
                .accessibilityLabel("En repòs")
        case .listening(let since):
            ProgressView(
                timerInterval: since...since.addingTimeInterval(Self.expectedCheckSeconds),
                countsDown: false,
                label: { EmptyView() },
                currentValueLabel: { EmptyView() }
            )
            .progressViewStyle(.circular)
            .tint(.white)
            .frame(width: 18, height: 18)
            .accessibilityLabel("Comprovant")
        case .verdict(let verdict, _, _):
            VerdictBadge(verdict: verdict, color: verdict.videoColor, size: 20)
        }
    }

    private static let expectedCheckSeconds: TimeInterval = 12
}

struct VerdictBadge: View {
    let verdict: Verdict
    let color: Color
    let size: CGFloat

    var body: some View {
        Image(systemName: verdict.symbolName)
            .resizable()
            .symbolRenderingMode(.palette)
            .foregroundStyle(.white, color)
            .frame(width: size, height: size)
            .accessibilityLabel(verdict.label)
    }
}
