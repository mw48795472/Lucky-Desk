plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Package only the shared, reviewed helper, never fixtures or test scripts.
val assistAssets = layout.buildDirectory.dir("generated/naverAssets")
val copyNaverAssist = tasks.register<Sync>("copyNaverAssist") {
    val source = rootProject.file("../../naver_assist/fill.js")
    require(source.isFile) { "Missing naver_assist/fill.js. Build from a full checkout." }
    from(source) { into("assist") }
    into(assistAssets)
}

android {
    namespace = "app.luckbunny.luck_bunny"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = providers.gradleProperty("luckNdk").orNull ?: flutter.ndkVersion
    sourceSets.getByName("main").assets.srcDir(assistAssets)

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_11.toString()
    }

    defaultConfig {
        // This ID is permanent. Older, per-run debug keys cannot authorize an update.
        applicationId = "app.luckbunny.mobile"
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".dev"
        }
        release {
            // Sign separately after build verification. No fallback to a disposable key.
            signingConfig = null
        }
    }
}

tasks.named("preBuild").configure { dependsOn(copyNaverAssist) }

flutter {
    source = "../.."
}
