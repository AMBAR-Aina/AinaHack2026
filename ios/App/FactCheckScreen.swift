import SwiftUI

// The landing page style from DESIGN.md: paper, a wood eyebrow over a bold headline, a white card and
// an Ampolla primary button. The dark preview mirrors what the Live Activity shows on top of video.
struct FactCheckScreen: View {
    @ObservedObject var mode: FactCheckMode

    var body: some View {
        ZStack(alignment: .bottom) {
            Brand.paper.ignoresSafeArea()
            Image("HalftoneWaveHero")
                .resizable()
                .scaledToFit()
                .frame(maxWidth: .infinity)
                .ignoresSafeArea(edges: .bottom)
                .accessibilityHidden(true)
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    Image("WordmarkOnLight")
                        .resizable()
                        .scaledToFit()
                        .frame(height: 40)
                        .accessibilityLabel("Falç")
                    Text("Mentre mires reels")
                        .font(.system(size: 13, weight: .bold))
                        .tracking(1.5)
                        .textCase(.uppercase)
                        .foregroundStyle(Brand.fusta)
                        .padding(.top, 40)
                    Text("Verificació en directe.")
                        .font(.system(size: 40, weight: .bold))
                        .tracking(-1.4)
                        .foregroundStyle(Brand.ink)
                        .padding(.top, 8)
                    Text(
                        "S'envien l'àudio i captures de pantalla al servidor de verificació; no es desen. Pots aturar la captura en qualsevol moment."
                    )
                    .font(.body)
                    .foregroundStyle(Brand.grey)
                    .padding(.top, 12)
                    preview.padding(.top, 28)
                    actionButton.padding(.top, 20)
                    if !mode.message.isEmpty {
                        errorCard.padding(.top, 16)
                    }
                }
                .padding(24)
            }
        }
        .tint(Brand.ampolla)
    }

    private var preview: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                FalcTag(state: mode.display)
                Spacer()
                Text(status).font(.caption.weight(.semibold)).foregroundStyle(.white.opacity(0.7))
            }
            if case .verdict(let verdict, let claim, let reason) = mode.display {
                VerdictBanner(verdict: verdict, claim: claim, reason: reason)
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, minHeight: 120, alignment: .topLeading)
        .background(Brand.ampolla3, in: RoundedRectangle(cornerRadius: 20))
    }

    private var status: String {
        switch (mode.phase, mode.display) {
        case (.idle, _): "En repòs"
        case (_, .verdict(let verdict, _, _)): verdict.label.uppercased()
        default: "Escoltant…"
        }
    }

    private var actionButton: some View {
        Button {
            if mode.phase == .idle {
                mode.start()
            } else {
                Task { await mode.stop() }
            }
        } label: {
            Text(mode.phase == .idle ? "Inicia la verificació" : "Atura la verificació")
                .font(.system(size: 17, weight: .medium))
                .foregroundStyle(.white)
                .frame(maxWidth: .infinity, minHeight: 52)
                .background(
                    mode.phase == .idle ? Brand.ampolla : Brand.ink,
                    in: RoundedRectangle(cornerRadius: 10)
                )
        }
        .disabled(mode.phase == .selecting || mode.phase == .stopping)
        .opacity(mode.phase == .selecting || mode.phase == .stopping ? 0.5 : 1)
    }

    private var errorCard: some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: "exclamationmark.circle").foregroundStyle(Brand.fustaDark)
            Text(mode.message).font(.subheadline).foregroundStyle(Brand.ink)
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.white, in: RoundedRectangle(cornerRadius: 16))
        .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(Brand.line))
    }
}
