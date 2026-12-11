# iOS: SwiftUI, ScreenCaptureKit and ActivityKit; owner Lluc (`Lluc24`).
- Follow the root AGENTS.md. Generate the project with XcodeGen; do not commit generated Xcode files.
- `App/` captures and sends audio; `Widget/` presents the Live Activity; `Shared/` contains its attributes.
- Capture only with system picker consent. Do not store or upload screen frames or microphone audio.
- Build and verify with Xcode 27 on a physical iPhone running iOS 27.
- Planned Key Moment & AI Slop filter (`docs/MOBILE_SLOP_AND_KEY_MOMENT_TODO.md`): iOS sandboxing blocks overlays over third-party apps, so native X/Instagram uses on-device Vision OCR (`VNRecognizeTextRequest`) on `ScreenCaptureKit` frames -> `POST /v1/screen/check` -> Dynamic Island / Live Activity.
- For inline tweet blur + Semàfor badges on `x.com` (iOS & macOS), add a Safari Web Extension (Manifest V3) calling `POST /v1/screen/check`.
