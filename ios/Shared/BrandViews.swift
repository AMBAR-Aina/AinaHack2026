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
                timerInterval: since...since.addingTimeInterval(DisplayState.listeningLoopSeconds),
                countsDown: false,
                label: { EmptyView() },
                currentValueLabel: { EmptyView() }
            )
            .progressViewStyle(.circular)
            .tint(.white)
            .frame(width: 18, height: 18)
            .accessibilityLabel("Comprovant")
        case .verdict(let verdict, _, _, _):
            VerdictBadge(verdict: verdict, color: verdict.videoColor, size: 20)
        }
    }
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

struct PixelLight: View {
    let color: Color
    let size: CGFloat

    var body: some View {
        Image("PixelLight-escoltant")
            .renderingMode(.template)
            .resizable()
            .scaledToFit()
            .frame(width: size, height: size)
            .foregroundStyle(color)
    }
}

struct FalcPill: View {
    let state: DisplayState

    var body: some View {
        HStack(spacing: 0) {
            Image("SymbolOnDark").resizable().scaledToFit().frame(height: 19)
            Text("falç").font(.system(size: 16, weight: .bold)).foregroundStyle(.white).padding(.leading, 6)
            Rectangle().fill(.white.opacity(0.25)).frame(width: 1, height: 16).padding(.horizontal, 10)
            switch state {
            case .verdict(let verdict, _, _, _):
                HStack(spacing: 4) {
                    ForEach([Verdict.red, .amber, .green], id: \.self) { light in
                        PixelLight(color: light == verdict ? light.videoColor : Brand.pixelOff, size: 14)
                    }
                }
                Text(verdict.label.uppercased())
                    .font(.system(size: 13, weight: .bold))
                    .tracking(1.3)
                    .foregroundStyle(verdict.videoColor)
                    .padding(.leading, 10)
            default:
                LiveIndicator(state: state).frame(width: 16, height: 16)
            }
        }
        .padding(.leading, 12)
        .padding(.trailing, 14)
        .frame(height: 40)
        .background(.black.opacity(0.86), in: Capsule())
        .accessibilityElement(children: .combine)
    }
}

struct VerdictExplanation: View {
    let verdict: Verdict
    let claim: String
    let reason: String
    let sources: [Source]

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(verdict.title.uppercased())
                .font(.system(size: 11, weight: .bold))
                .tracking(1.1)
                .foregroundStyle(verdict.videoColor)
            Text(claim).font(.system(size: 17, weight: .bold)).foregroundStyle(.white).lineLimit(2)
            HStack(alignment: .top, spacing: 10) {
                RoundedRectangle(cornerRadius: 2).fill(Brand.ampollaAccent).frame(width: 3)
                VStack(alignment: .leading, spacing: 2) {
                    Text("QUÈ DIUEN LES DADES")
                        .font(.system(size: 10, weight: .bold))
                        .tracking(1)
                        .foregroundStyle(.white.opacity(0.6))
                    Text(reason).font(.system(size: 14)).foregroundStyle(.white).lineLimit(3)
                }
            }
            .fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 10) {
                if let source = sources.first {
                    Label(source.title, systemImage: "cylinder.split.1x2")
                        .font(.caption)
                        .foregroundStyle(.white.opacity(0.7))
                        .lineLimit(1)
                }
                Spacer(minLength: 0)
                Link(destination: DisplayState.historyURL) {
                    Text("Veure-ho tot")
                        .font(.system(size: 13, weight: .bold))
                        .foregroundStyle(.white)
                        .padding(.horizontal, 12)
                        .frame(height: 30)
                        .background(Brand.ampolla, in: RoundedRectangle(cornerRadius: 10))
                }
            }
        }
    }
}
