import ActivityKit
import Foundation

@MainActor
final class LiveActivityPresenter {
    private var activity: Activity<FactCheckActivityAttributes>?
    private var currentState: DisplayState?

    init() {
        let leftovers = Activity<FactCheckActivityAttributes>.activities
        Task {
            for leftover in leftovers {
                await leftover.end(nil, dismissalPolicy: .immediate)
            }
        }
    }

    func start() throws {
        activity = try Activity.request(
            attributes: FactCheckActivityAttributes(),
            content: ActivityContent(state: .hidden, staleDate: nil),
            pushType: nil
        )
        currentState = .hidden
    }

    func update(_ state: DisplayState) async {
        if let activity, state != currentState {
            currentState = state
            let content = ActivityContent(state: state, staleDate: nil)
            if case .verdict(let verdict, let reason, _) = state, state.interruptsViewer {
                await activity.update(
                    content,
                    alertConfiguration: AlertConfiguration(
                        title: LocalizedStringResource(stringLiteral: verdict.label),
                        body: LocalizedStringResource(stringLiteral: reason),
                        sound: .default
                    )
                )
            } else {
                await activity.update(content)
            }
        }
    }

    func stop() async {
        if let activity { await activity.end(nil, dismissalPolicy: .immediate) }
        activity = nil
        currentState = nil
    }
}
