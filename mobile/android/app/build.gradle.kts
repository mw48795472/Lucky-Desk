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
    ndkVersion = flutter.ndkVersion
    sourceSets.getByName("main").assets.srcDir(assistAssets)

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_11.toString()
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "app.luckbunny.luck_bunny"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    buildTypes {
        release {
            // TODO: Add your own signing config for the release build.
            // Signing with the debug keys for now, so `flutter run --release` works.
            signingConfig = signingConfigs.getByName("debug")
        }
    }
}

tasks.named("preBuild").configure { dependsOn(copyNaverAssist) }

flutter {
    source = "../.."
}
