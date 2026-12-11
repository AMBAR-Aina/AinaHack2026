import AVFoundation
import SwiftUI
import os

@MainActor
final class StudioModel: ObservableObject {
    enum Phase {
        case idle, recording, finishing
    }

    struct Phrase: Identifiable {
        enum State {
            case transcribing
            case transcriptionFailed
            case text(String, Verdict?)
            case checkFailed(String)
        }

        let id = UUID()
        var state: State
    }

    @Published private(set) var phase = Phase.idle
    @Published private(set) var phrases: [Phrase] = []
    @Published private(set) var claims: [Claim] = []
    @Published private(set) var elapsedSeconds = 0.0
    @Published var message = ""

    private var recorder: DraftRecorder?
    private var pendingPhraseCount = 0
    private var startedAt = Date()
    private var timerTask: Task<Void, Never>?

    func recordTapped() {
        switch phase {
        case .idle:
            AVAudioApplication.requestRecordPermission { granted in
                Task { @MainActor in
                    if granted {
                        self.start()
                    } else {
                        self.message = "Sense permís de micròfon no es pot enregistrar l'esborrany."
                    }
                }
            }
        case .recording:
            recorder?.stop()
        case .finishing:
            break
        }
    }

    private func start() {
        message = ""
        phrases = []
        claims = []
        pendingPhraseCount = 0
        elapsedSeconds = 0
        startedAt = Date()
        do {
            let client = try StudioClient()
            let recorder = DraftRecorder(
                onPhrase: { [weak self] wav in
                    Task { @MainActor in self?.addPhrase(client: client, wav: wav) }
                },
                onFinished: { [weak self] in
                    Task { @MainActor in self?.recordingFinished() }
                },
                onError: { [weak self] error in
                    Task { @MainActor in self?.message = error.localizedDescription }
                }
            )
            try recorder.start()
            self.recorder = recorder
            phase = .recording
            timerTask = Task { [weak self, startedAt] in
                while !Task.isCancelled {
                    try? await Task.sleep(for: .milliseconds(Self.timerIntervalMilliseconds))
                    self?.elapsedSeconds = Date().timeIntervalSince(startedAt)
                }
            }
        } catch {
            message = error.localizedDescription
        }
    }

    private func addPhrase(client: StudioClient, wav: Data) {
        let phrase = Phrase(state: .transcribing)
        phrases.append(phrase)
        pendingPhraseCount += 1
        Task { await transcribe(client: client, id: phrase.id, wav: wav) }
    }

    private func transcribe(client: StudioClient, id: UUID, wav: Data) async {
        do {
            let text = try await client.transcribe(wav: wav)
                .trimmingCharacters(in: .whitespacesAndNewlines)
            if text.isEmpty {
                phrases.removeAll { $0.id == id }
            } else {
                setPhrase(id, .text(text, nil))
                await checkPhrase(client: client, id: id, text: text)
            }
        } catch {
            Self.logger.error("Transcription of a \(wav.count) byte phrase failed: \(error)")
            setPhrase(id, .transcriptionFailed)
        }
        finishPhrase()
    }

    private func checkPhrase(client: StudioClient, id: UUID, text: String) async {
        do {
            let factCheck = try await client.checkText(text: text)
            let mostSevere = factCheck.claims.map(\.verdict).max { $0.severity < $1.severity }
            setPhrase(id, .text(text, mostSevere))
            claims.append(contentsOf: factCheck.claims)
        } catch {
            Self.logger.error("Fact check of \"\(text)\" failed: \(error)")
            setPhrase(id, .checkFailed(text))
        }
    }

    private func setPhrase(_ id: UUID, _ state: Phrase.State) {
        if let index = phrases.firstIndex(where: { $0.id == id }) {
            phrases[index].state = state
        }
    }

    private func recordingFinished() {
        recorder = nil
        timerTask?.cancel()
        timerTask = nil
        phase = .finishing
        if pendingPhraseCount == 0 { phase = .idle }
    }

    private func finishPhrase() {
        pendingPhraseCount -= 1
        if phase == .finishing && pendingPhraseCount == 0 { phase = .idle }
    }

    var showsNoClaims: Bool {
        phase == .idle && !phrases.isEmpty && claims.isEmpty
    }

    private static let timerIntervalMilliseconds = 200
    private static let logger = Logger(subsystem: "com.ainahack.ambar", category: "Studio")
}

extension Verdict {
    var severity: Int {
        switch self {
        case .green: 0
        case .amber: 1
        case .red: 2
        }
    }
}

struct StudioView: View {
    @StateObject private var model = StudioModel()

    var body: some View {
        ZStack {
            Brand.paper.ignoresSafeArea()
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    Text("Per a creadors")
                        .font(.system(size: 13, weight: .bold))
                        .tracking(1.5)
                        .textCase(.uppercase)
                        .foregroundStyle(Brand.fusta)
                    Text("Comprova el teu guió.")
                        .font(.system(size: 40, weight: .bold))
                        .tracking(-1.4)
                        .foregroundStyle(Brand.ink)
                        .padding(.top, 8)
                    Text(
                        "Llegeix l'esborrany en veu alta. Cada frase apareix escrita i verificada mentre parles, abans que publiquis."
                    )
                    .font(.body)
                    .foregroundStyle(Brand.grey)
                    .padding(.top, 12)
                    recordButton.padding(.top, 20)
                    statusText.padding(.top, 12)
                    if !model.message.isEmpty {
                        Text(model.message)
                            .font(.subheadline)
                            .foregroundStyle(Brand.fustaDark)
                            .padding(.top, 16)
                    }
                    if !model.phrases.isEmpty {
                        Text("El que has dit").font(.headline).foregroundStyle(Brand.ink)
                            .padding(.top, 28)
                        ForEach(model.phrases) { phrase in
                            PhraseView(phrase: phrase).padding(.top, 8)
                        }
                    }
                    if !model.claims.isEmpty {
                        Text("Afirmacions").font(.headline).foregroundStyle(Brand.ink)
                            .padding(.top, 28)
                        ForEach(Array(model.claims.enumerated()), id: \.offset) { _, claim in
                            ClaimCard(claim: claim).padding(.top, 8)
                        }
                    }
                    if model.showsNoClaims {
                        Text("No s'han trobat afirmacions verificables.")
                            .font(.subheadline)
                            .foregroundStyle(Brand.grey)
                            .padding(.top, 16)
                    }
                }
                .padding(24)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
        .tint(Brand.ampolla)
    }

    private var recordButton: some View {
        Button {
            model.recordTapped()
        } label: {
            Text(model.phase == .recording ? "Atura i comprova" : "Enregistra l'esborrany")
                .font(.system(size: 17, weight: .medium))
                .foregroundStyle(.white)
                .frame(maxWidth: .infinity, minHeight: 52)
                .background(
                    model.phase == .recording ? Brand.ink : Brand.ampolla,
                    in: RoundedRectangle(cornerRadius: 10)
                )
        }
        .disabled(model.phase == .finishing)
        .opacity(model.phase == .finishing ? 0.5 : 1)
        .accessibilityIdentifier("studio_record_button")
    }

    private var statusText: some View {
        HStack(spacing: 8) {
            if model.phase == .recording {
                Text(formatSeconds(model.elapsedSeconds))
                    .monospacedDigit()
                    .foregroundStyle(Brand.ink)
                Text("Enregistrant… cada frase apareix quan fas una pausa")
            } else if model.phase == .finishing {
                ProgressView()
                Text("Acabant de verificar les últimes frases…")
            } else {
                Text("Toca per llegir el teu esborrany")
            }
        }
        .font(.subheadline)
        .foregroundStyle(Brand.grey)
    }

    private func formatSeconds(_ seconds: Double) -> String {
        let wholeSeconds = Int(seconds)
        return String(format: "%d:%02d", wholeSeconds / 60, wholeSeconds % 60)
    }
}

private struct PhraseView: View {
    let phrase: StudioModel.Phrase

    var body: some View {
        switch phrase.state {
        case .transcribing:
            bubble("Transcrivint…", foreground: Brand.grey, accent: nil)
        case .transcriptionFailed:
            bubble("No s'ha pogut transcriure aquest fragment.", foreground: Brand.grey, accent: .red)
        case .text(let text, let verdict):
            bubble(text, foreground: Brand.ink, accent: verdict?.videoColor)
        case .checkFailed(let text):
            bubble(text, foreground: Brand.grey, accent: nil)
        }
    }

    private func bubble(_ text: String, foreground: Color, accent: Color?) -> some View {
        Text(text)
            .font(.body)
            .foregroundStyle(foreground)
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.white, in: RoundedRectangle(cornerRadius: 12))
            .overlay(
                RoundedRectangle(cornerRadius: 12)
                    .strokeBorder(accent ?? Brand.line, lineWidth: accent == nil ? 1 : 2)
            )
    }
}

private struct ClaimCard: View {
    let claim: Claim

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(claim.verdict.label)
                .font(.caption.bold())
                .foregroundStyle(claim.verdict.videoColor)
                .padding(.horizontal, 8)
                .padding(.vertical, 4)
                .background(claim.verdict.videoColor.opacity(0.15), in: Capsule())
            Text(claim.text).font(.headline).foregroundStyle(Brand.ink)
            Text(claim.reason).font(.subheadline).foregroundStyle(Brand.grey)
            if !claim.suggestedRewrite.isEmpty {
                Text("Correcció suggerida").font(.caption).foregroundStyle(Brand.grey)
                Text(claim.suggestedRewrite).foregroundStyle(Brand.ink)
            }
            if !claim.sources.isEmpty {
                Text("Fonts").font(.caption).foregroundStyle(Brand.grey)
                ForEach(claim.sources, id: \.url) { source in
                    Link(source.title, destination: source.url).font(.subheadline)
                }
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.white, in: RoundedRectangle(cornerRadius: 16))
        .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(Brand.line))
    }
}
