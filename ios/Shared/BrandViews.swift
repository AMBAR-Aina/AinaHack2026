import SwiftUI

// Kit / Falç Pill: the symbol, "falç" and the pixel light in the traffic-light colour.
struct FalcTag: View {
    let state: DisplayState

    var body: some View {
        HStack(spacing: 6) {
            Image("SymbolOnDark").resizable().scaledToFit().frame(height: 17)
            Text("falç").font(.system(size: 13, weight: .bold)).foregroundStyle(.white)
            PixelLight(state: state).frame(width: 12, height: 12)
        }
        .padding(.vertical, 6)
        .padding(.leading, 10)
        .padding(.trailing, 12)
        .background(Brand.pill, in: Capsule())
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(accessibilityText)
    }

    private var accessibilityText: String {
        switch state {
        case .verdict(let verdict, _, _): "Falç: \(verdict.label)"
        default: "Falç"
        }
    }
}

struct PixelLight: View {
    let state: DisplayState

    var body: some View {
        Image(state.pixelLightAsset)
            .resizable()
            .scaledToFit()
            .opacity(state == .hidden ? 0.5 : 1)
            .accessibilityHidden(true)
    }
}

struct TrafficLight: View {
    let verdict: Verdict

    var body: some View {
        VStack(spacing: 4) {
            ForEach([Verdict.red, .amber, .green], id: \.self) { light in
                Circle()
                    .fill(light == verdict ? light.videoColor : Brand.unlitLight)
                    .frame(width: 9, height: 9)
            }
        }
        .padding(.vertical, 6)
        .padding(.horizontal, 4)
        .background(.black, in: Capsule())
        .accessibilityHidden(true)
    }
}

// Kit / Verdict Banner: dark glass, a border in the verdict colour, the traffic light and the verdict.
struct VerdictBanner: View {
    let verdict: Verdict
    let claim: String
    let reason: String
    var lineLimit = 3

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            TrafficLight(verdict: verdict)
            VStack(alignment: .leading, spacing: 4) {
                Text(verdict.title).font(.subheadline.bold()).foregroundStyle(verdict.videoColor)
                Text(claim).font(.headline).foregroundStyle(.white).lineLimit(lineLimit)
                Text(reason).font(.caption).foregroundStyle(.white.opacity(0.85)).lineLimit(lineLimit)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.vertical, 12)
        .padding(.horizontal, 14)
        .background(Brand.glass, in: RoundedRectangle(cornerRadius: 16))
        .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(verdict.videoColor, lineWidth: 2))
        .accessibilityElement(children: .combine)
    }
}
