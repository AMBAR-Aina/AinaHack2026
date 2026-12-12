plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.ktlint)
}

android {
    namespace = "com.ainahack.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.ainahack.app"
        minSdk = 29
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
        val liveUrl = providers.gradleProperty("liveUrl").getOrElse("wss://ainahack2026-iota.vercel.app/v1/live")
        buildConfigField("String", "LIVE_URL", "\"$liveUrl\"")
    }
    buildFeatures {
        buildConfig = true
    }
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    implementation(libs.okhttp)
}
