# iOS: SwiftUI, ScreenCaptureKit and ActivityKit; owner Lluc (`Lluc24`).
- Follow the root AGENTS.md. Generate the project with XcodeGen; do not commit generated Xcode files.
- `App/` captures and streams; `Widget/` presents the Live Activity; `Shared/` contains its attributes.
- Talk to the server only through [the live protocol](../docs/LIVE_PROTOCOL.md): stream app audio and screenshots, render the `display` state. No decisions on the phone.
- Capture only with system picker consent. Never store frames or audio on the phone; never capture the microphone.
- `LIVE_URL` defaults to the Vercel deployment; for a local API pass `LIVE_URL=ws://<mac>.local:8000/v1/live` to xcodebuild.
- Build and verify with Xcode 27 on a physical iPhone running iOS 27.
- Every merge to main that touches ios/ uploads to TestFlight via `make ios-testflight` (API key in ~/.appstoreconnect/private_keys).
