import AVFoundation
import SwiftUI
import os

@MainActor
final class StudioModel: ObservableObject {
    enum Phase: Equatable {
        case idle
        case recording(pendingChecks: Int)
        case checking(pendingChecks: Int)
    }

    @Published var draft = ""
    @Published private(set) var phase = Phase.idle
    @Published private(set) var claims: [Claim] = []
    @Published private(set) var message = ""

    private var recorder: DraftRecorder?

    var isIdle: Bool { phase == .idle }

    var isRecording: Bool {
        if case .recording = phase { true } else { false }
    }

    var isChecking: Bool {
        if case .checking = phase { true } else { false }
    }

    var canCheck: Bool { isIdle && !draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
    var canClear: Bool { isIdle && (!draft.isEmpty || !claims.isEmpty) }

    func check(accessToken: @escaping @Sendable () async throws -> String) {
        let text = draft
        claims = []
        message = ""
        phase = .checking(pendingChecks: 1)
        Task {
            do {
                await checkText(text, accessToken: try await accessToken())
            } catch {
                message = error.localizedDescription
                finishCheck()
            }
        }
    }

    func clear() {
        draft = ""
        claims = []
        message = ""
    }

    func recordTapped(accessToken: @escaping @Sendable () async throws -> String) {
        switch phase {
        case .idle:
            AVAudioApplication.requestRecordPermission { granted in
                Task { @MainActor in
                    if granted {
                        self.startRecording(accessToken: accessToken)
                    } else {
                        self.message = "Sense permís de micròfon no es pot gravar."
                    }
                }
            }
        case .recording:
            recorder?.stop()
        case .checking:
            break
        }
    }

    private func startRecording(accessToken: @escaping @Sendable () async throws -> String) {
        clear()
        do {
            let client = try APIClient()
            let recorder = DraftRecorder(
                onPhrase: { [weak self] wav in
                    Task { @MainActor in self?.addPhrase(client: client, wav: wav, accessToken: accessToken) }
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
            phase = .recording(pendingChecks: 0)
        } catch {
            message = error.localizedDescription
        }
    }

    private func addPhrase(client: APIClient, wav: Data, accessToken: @escaping @Sendable () async throws -> String) {
        phase = Self.adding(1, to: phase)
        Task {
            do {
                let text = try await client.transcribe(wav: wav).trimmingCharacters(in: .whitespacesAndNewlines)
                if !text.isEmpty {
                    draft = draft.isEmpty ? text : "\(draft) \(text)"
                    await checkText(text, accessToken: try await accessToken())
                } else {
                    finishCheck()
                }
            } catch {
                Self.logger.error("Transcription of a \(wav.count) byte phrase failed: \(error)")
                message = error.localizedDescription
                finishCheck()
            }
        }
    }

    private func checkText(_ text: String, accessToken: String) async {
        do {
            claims.append(contentsOf: try await APIClient().checkText(text, accessToken: accessToken).claims)
        } catch {
            Self.logger.error("Fact check of \"\(text)\" failed: \(error)")
            message = error.localizedDescription
        }
        finishCheck()
    }

    private func recordingFinished() {
        recorder = nil
        if case .recording(let pendingChecks) = phase {
            phase = pendingChecks == 0 ? .idle : .checking(pendingChecks: pendingChecks)
        }
    }

    private func finishCheck() {
        phase = Self.adding(-1, to: phase)
    }

    static func adding(_ change: Int, to phase: Phase) -> Phase {
        switch phase {
        case .idle: .idle
        case .recording(let pendingChecks): .recording(pendingChecks: pendingChecks + change)
        case .checking(let pendingChecks):
            pendingChecks + change == 0 ? .idle : .checking(pendingChecks: pendingChecks + change)
        }
    }

    private static let logger = Logger(subsystem: "cat.fals", category: "Studio")
}

struct StudioView: View {
    @ObservedObject var auth: AuthModel
    @StateObject private var model = StudioModel()
    @FocusState private var isEditing: Bool

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                inputCard
                if !model.message.isEmpty {
                    Text(model.message).font(.footnote).foregroundStyle(Brand.grey)
                }
                if !model.claims.isEmpty {
                    VerdictTally(verdicts: model.claims.map(\.verdict)).padding(.horizontal, 4)
                    ForEach(Array(model.claims.enumerated()), id: \.offset) { _, claim in
                        ClaimCard(claim: claim)
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 24)
        }
        .scrollDismissesKeyboard(.interactively)
        .background(Brand.paper.ignoresSafeArea())
        .animation(.easeOut(duration: 0.3), value: model.claims)
    }

    private var inputCard: some View {
        VStack(spacing: 12) {
            if model.isRecording {
                RecordingWave().frame(height: 120)
            } else {
                TextEditor(text: $model.draft)
                    .focused($isEditing)
                    .font(.system(size: 16))
                    .foregroundStyle(Brand.ink)
                    .scrollContentBackground(.hidden)
                    .frame(height: 120)
                    .disabled(!model.isIdle)
                    .accessibilityLabel("Guió")
                    .accessibilityIdentifier("studio_draft")
            }
            HStack {
                Button {
                    isEditing = false
                    model.recordTapped { [auth] in try await auth.validAccessToken() }
                } label: {
                    Image(systemName: model.isRecording ? "stop.fill" : "mic")
                        .font(.system(size: 18, weight: .semibold))
                        .foregroundStyle(model.isRecording ? .white : Brand.ampolla)
                        .frame(width: 44, height: 44)
                        .background(model.isRecording ? Verdict.red.lightColor : .white, in: Circle())
                        .overlay(Circle().strokeBorder(model.isRecording ? .clear : Brand.line))
                }
                .disabled(model.isChecking)
                .accessibilityLabel(model.isRecording ? "Atura" : "Grava")
                .accessibilityIdentifier("studio_record_button")
                Spacer()
                if model.canClear {
                    Button(action: model.clear) {
                        Image(systemName: "xmark")
                            .font(.system(size: 16, weight: .semibold))
                            .foregroundStyle(Brand.grey)
                            .frame(width: 44, height: 44)
                    }
                    .accessibilityLabel("Esborra")
                }
                Button {
                    isEditing = false
                    model.check { [auth] in try await auth.validAccessToken() }
                } label: {
                    Group {
                        if model.isChecking {
                            ProgressView().tint(.white)
                        } else {
                            Image(systemName: "arrow.up").font(.system(size: 18, weight: .semibold))
                        }
                    }
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(Brand.ampolla, in: Circle())
                    .opacity(model.canCheck || model.isChecking ? 1 : 0.4)
                }
                .disabled(!model.canCheck)
                .accessibilityLabel("Verifica")
                .accessibilityIdentifier("studio_check_button")
            }
        }
        .padding(16)
        .background(.white, in: RoundedRectangle(cornerRadius: 20))
        .overlay(RoundedRectangle(cornerRadius: 20).strokeBorder(Brand.line))
    }
}

private struct ClaimCard: View {
    let claim: Claim

    var body: some View {
        PaperCard {
            HStack(alignment: .top, spacing: 12) {
                VerdictBadge(verdict: claim.verdict, color: claim.verdict.lightColor, size: 20)
                VStack(alignment: .leading, spacing: 6) {
                    Text(claim.text).font(.system(size: 15, weight: .semibold)).foregroundStyle(Brand.ink)
                    Text(claim.reason).font(.system(size: 13)).foregroundStyle(Brand.grey)
                    if let source = claim.sources.first {
                        SourceLink(source: source)
                    }
                }
            }
        }
    }
}

private struct RecordingWave: View {
    var body: some View {
        TimelineView(.animation) { context in
            let seconds = context.date.timeIntervalSinceReferenceDate
            HStack(spacing: 5) {
                ForEach(0..<Self.barCount, id: \.self) { bar in
                    Capsule()
                        .fill(Brand.ampolla)
                        .frame(width: 5, height: height(bar: bar, seconds: seconds))
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .accessibilityLabel("Gravant")
    }

    private func height(bar: Int, seconds: TimeInterval) -> CGFloat {
        let wave = (sin(seconds * 5 + Double(bar) * 0.7) + 1) / 2
        return 12 + 48 * wave
    }

    private static let barCount = 24
}
