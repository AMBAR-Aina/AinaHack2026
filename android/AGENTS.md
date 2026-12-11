# Android: Kotlin, Gradle Kotlin DSL, AGP. One module `app`, package com.ainahack.app.
Runs beside Instagram through an accessibility service limited to `com.instagram.android`.
- InstagramWatcherService.kt: receives Instagram's accessibility events. Its scope lives in res/xml/instagram_watcher_service.xml.
- MainActivity.kt: the launcher screen; sends the user to accessibility settings to enable the service.
- Versions only in gradle/libs.versions.toml. Build: `./gradlew assembleDebug` (needs JDK 17 and the Android SDK).
