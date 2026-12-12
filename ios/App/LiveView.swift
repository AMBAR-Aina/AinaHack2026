import SwiftUI

struct LiveView: View {
    @ObservedObject var auth: AuthModel
    @ObservedObject var mode: FactCheckMode
    @State private var isPulsing = false

    var body: some View {
        VStack(spacing: 56) {
            ZStack {
                if mode.isOn {
                    ForEach(0..<2) { ring in
                        Circle()
                            .fill(Brand.ampollaAccent)
                            .scaleEffect(isPulsing ? 1.7 : 1)
                            .opacity(isPulsing ? 0 : 0.45)
                            .animation(
                                .easeOut(duration: 2.4).repeatForever(autoreverses: false).delay(Double(ring) * 1.2),
                                value: isPulsing
                            )
                            .allowsHitTesting(false)
                    }
                }
                Button {
                    mode.toggle { [auth] in try await auth.validAccessToken() }
                } label: {
                    Image(mode.isOn ? "SymbolOnDark" : "SymbolOnLight")
                        .resizable()
                        .scaledToFit()
                        .frame(height: 96)
                        .frame(width: 208, height: 208)
                        .background(mode.isOn ? Brand.ampolla : .white, in: Circle())
                        .overlay(Circle().strokeBorder(mode.isOn ? Brand.ampolla : Brand.line))
                        .shadow(color: (mode.isOn ? Brand.ampolla : Brand.ink).opacity(0.15), radius: 16, y: 8)
                }
                .buttonStyle(.plain)
                .disabled(mode.isStopping)
                .accessibilityLabel(mode.isOn ? "Atura" : "Comença")
                .accessibilityIdentifier("live_toggle")
            }
            .frame(width: 208, height: 208)
            .onChange(of: mode.isOn, initial: true) { _, isOn in isPulsing = isOn }
            VStack(spacing: 12) {
                if mode.isOn {
                    Button {
                        mode.requestCheck()
                    } label: {
                        FalcPill(state: mode.display)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Comprova")
                    .accessibilityIdentifier("live_check")
                }
                if !mode.message.isEmpty {
                    Text(mode.message)
                        .font(.footnote)
                        .foregroundStyle(Brand.grey)
                        .multilineTextAlignment(.center)
                }
            }
            .frame(height: 64, alignment: .top)
        }
        .padding(.horizontal, 32)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .overlay(alignment: .topTrailing) {
            Toggle(isOn: Binding(get: { mode.liveMode == .auto }, set: { mode.liveMode = $0 ? .auto : .tap })) {
                Image(systemName: mode.liveMode == .auto ? "bolt.badge.automatic.fill" : "bolt.badge.automatic")
                    .font(.title3)
            }
            .toggleStyle(.button)
            .tint(Brand.ampolla)
            .foregroundStyle(mode.liveMode == .auto ? Brand.ampolla : Brand.grey)
            .padding(20)
            .accessibilityLabel("Comprovació automàtica")
            .accessibilityIdentifier("live_auto")
        }
        .background(Brand.paper.ignoresSafeArea())
    }
}
