import SwiftUI

@main
struct AmbarApp: App {
    @StateObject private var capture = CaptureManager()

    var body: some Scene {
        WindowGroup {
            VStack(alignment: .leading, spacing: 16) {
                Text("Àmbar").font(.largeTitle.bold())
                Text("Mode de verificació").font(.title2)
                Text("Només s'envia l'àudio compartit al servidor de verificació. Pots aturar la captura en qualsevol moment.")
                    .foregroundStyle(.secondary)
                Button(capture.phase == .idle ? "Inicia la verificació" : "Atura la verificació") {
                    if capture.phase == .idle {
                        capture.start()
                    } else {
                        Task { await capture.stop() }
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(capture.phase == .selecting || capture.phase == .starting || capture.phase == .stopping)
                if !capture.message.isEmpty {
                    Text(capture.message).foregroundStyle(.red)
                }
            }
            .padding(24)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}
