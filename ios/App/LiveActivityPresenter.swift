import ActivityKit
import Foundation

@MainActor
final class LiveActivityPresenter {
    private var activity: Activity<FactCheckActivityAttributes>?
    private var currentState: DisplayState?

    func start() throws {
        activity = try Activity.request(
            attributes: FactCheckActivityAttributes(),
            content: ActivityContent(state: .hidden, staleDate: nil),
            pushType: nil
        )
        currentState = .hidden
    }

    func update(_ state: DisplayState) async {
        guard let activity, state != currentState else { return }
        currentState = state
        await activity.update(ActivityContent(state: state, staleDate: nil))
    }

    func stop() async {
        if let activity { await activity.end(nil, dismissalPolicy: .immediate) }
        activity = nil
        currentState = nil
    }
}
