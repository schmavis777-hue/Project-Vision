import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val vCode = (project.findProperty("versionCode") as String?)?.toIntOrNull() ?: 1
val vName = (project.findProperty("versionName") as String?) ?: "0.1.0"

android {
    namespace = "ch.vision.app"
    compileSdk = 36

    defaultConfig {
        applicationId = "ch.vision.app"
        minSdk = 26
        targetSdk = 36
        versionCode = vCode
        versionName = vName
        ndk { abiFilters += listOf("arm64-v8a") }
    }

    signingConfigs {
        create("release") {
            // Testversion: Schlüssel im Repo. Eigener Schlüssel: VISION_KEYSTORE + VISION_KEYSTORE_PASSWORD setzen.
            storeFile = file(System.getenv("VISION_KEYSTORE") ?: "../signing/vision-test.jks")
            storePassword = System.getenv("VISION_KEYSTORE_PASSWORD") ?: "visiontest"
            keyAlias = System.getenv("VISION_KEY_ALIAS") ?: "vision"
            keyPassword = System.getenv("VISION_KEYSTORE_PASSWORD") ?: "visiontest"
        }
    }

    buildTypes {
        getByName("release") {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("release")
        }
        getByName("debug") {
            signingConfig = signingConfigs.getByName("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures { buildConfig = true }

    packaging { jniLibs { useLegacyPackaging = false } }
}

kotlin {
    compilerOptions { jvmTarget.set(JvmTarget.JVM_17) }
}

dependencies {
    implementation("androidx.webkit:webkit:1.14.0")
    implementation("androidx.appcompat:appcompat:1.7.1")
    implementation("androidx.activity:activity-ktx:1.10.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
    // Gemma direkt auf dem Handy (wie OpenUltron)
    implementation("com.google.ai.edge.litertlm:litertlm-android:0.21.0")
}
