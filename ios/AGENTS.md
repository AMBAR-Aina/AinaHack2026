# iOS: SwiftUI, ScreenCaptureKit and ActivityKit; owner Lluc (`Lluc24`).
- Follow the root AGENTS.md. Generate the project with XcodeGen; do not commit generated Xcode files.
- `App/` captures and sends audio; `Widget/` presents the Live Activity; `Shared/` contains its attributes.
- Capture only with system picker consent. Do not store or upload screen frames or microphone audio.
- Build and verify with Xcode 27 on a physical iPhone running iOS 27.
