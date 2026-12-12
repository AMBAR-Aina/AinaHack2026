# Android: Kotlin, Gradle Kotlin DSL, AGP. One module `app`, package com.ainahack.app.

## Layout
- LiveCaptureService.kt: foreground MediaProjection service; runs AudioStreamer (200 ms PCM) and
  ScreenshotSampler (400 px JPEG, 1/s).
- LiveConnection.kt: the /v1/live WebSocket (OkHttp): hello with the access token, binary frames,
  display messages, reconnect with backoff.
- VerdictOverlayService.kt: accessibility service that only hosts ReelPopup
  (TYPE_ACCESSIBILITY_OVERLAY); reads no screen content.
- ReelPopup.kt: the light (idle, listening ring, verdict); tapping idle starts a check, a verdict
  tap opens the card with the reason and source. DisplayBridge.kt holds the live state for the
  popup and the Live tab.
- MainActivity.kt: Google sign-in with PKCE; GoogleRedirectActivity.kt takes fals://auth back.
  SessionStore.kt keeps the verifier and the token. Then Live, Studio and History tabs;
  asks for accessibility, mic and capture consent.
- StudioPanel.kt: type or record a draft; words show live, each phrase is fact-checked.
  HistoryPanel.kt: the user's past checks (/v1/fact-checks).

## Rules
- Talks to the server only through docs/LIVE_PROTOCOL.md: streams app audio and screenshots,
  renders the `display` state. No decisions on the phone.
- Never store frames or audio on the phone; capture the microphone only while the creator records
  in Studio. Read open issues assigned to `laiamp` first (docs/MESSAGES.md).
- Versions only in gradle/libs.versions.toml.

## Workflow
- Build: `./gradlew assembleDebug` (needs JDK 17 and the Android SDK). `make check-android` runs
  ktlintCheck and lintDebug.
