# iOS: SwiftUI, ScreenCaptureKit and ActivityKit; owner Lluc (`Lluc24`).
- Follow the root AGENTS.md. Generate the project with XcodeGen; do not commit generated Xcode files.
- `App/` captures and streams; `Widget/` presents the Live Activity; `Shared/` contains its attributes.
- Talk to the server only through [the live protocol](../docs/LIVE_PROTOCOL.md): stream app audio and screenshots, render the `display` state. No decisions on the phone.
- Capture only with system picker consent. Never store frames or audio on the phone; never capture the microphone.
- Build and verify with Xcode 27 on a physical iPhone running iOS 27.
