# Android: Kotlin, Gradle Kotlin DSL, AGP. One module `app`, package com.ainahack.app.

## Layout
- LiveCaptureService.kt: foreground MediaProjection service; runs AudioStreamer (200 ms PCM) and
  ScreenshotSampler (400 px JPEG, 1/s).
- LiveConnection.kt: the /v1/live WebSocket (OkHttp): hello with the access token, binary frames,
  display messages, reconnect with backoff.
- VerdictOverlayService.kt: accessibility service that only hosts ReelPopup
  (TYPE_ACCESSIBILITY_OVERLAY); reads no screen content.
- ReelPopup.kt shows the last Display (verdict, claim, reason); LiveConnection hides it after
  5 s silent. DisplayBridge.kt holds the live state for the popup, notification and live tab.
- MainActivity.kt: sign-in (AuthClient.kt; SessionStore.kt keeps and refreshes the token), then
  Studio and live tabs; asks for accessibility, microphone and screen capture consent.
- StudioPanel.kt: the creator taps record; DraftRecorder cuts the microphone at pauses, each phrase
  is transcribed (/v1/transcriptions), shown, then fact-checked (/v1/fact-checks).

## Rules
- Talks to the server only through docs/LIVE_PROTOCOL.md: streams app audio and screenshots,
  renders the `display` state. No decisions on the phone.
- Never store frames or audio on the phone; capture the microphone only while the creator records
  in Studio. Read open issues assigned to `laiamp` first (docs/MESSAGES.md).
- Versions only in gradle/libs.versions.toml.

## Workflow
- Build: `./gradlew assembleDebug` (needs JDK 17 and the Android SDK). `make check-android` runs
  ktlintCheck and lintDebug.
