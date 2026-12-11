# iOS: SwiftUI, ScreenCaptureKit and ActivityKit; owner Lluc (`Lluc24`).
- Follow the root AGENTS.md. Generate the project with XcodeGen; do not commit generated Xcode files.
- `App/` captures and streams; `Widget/` presents the Live Activity; `Shared/` contains its attributes.
- Talk to the server only through [the live protocol](../docs/LIVE_PROTOCOL.md): stream app audio and screenshots, render the `display` state. No decisions on the phone.
- Capture only with system picker consent. Never store frames or audio on the phone; never capture the microphone.
- Build and verify with Xcode 27 on a physical iPhone running iOS 27.
- Planned Key Moment & AI Slop filter (`docs/MOBILE_SLOP_AND_KEY_MOMENT_TODO.md`): iOS sandboxing blocks overlays over third-party apps, so native X/Instagram uses on-device Vision OCR (`VNRecognizeTextRequest`) on `ScreenCaptureKit` frames -> `POST /v1/screen/check` -> Dynamic Island / Live Activity.
- For inline tweet blur + Semàfor badges on `x.com` (iOS & macOS), add a Safari Web Extension (Manifest V3) calling `POST /v1/screen/check`.
