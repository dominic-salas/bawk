plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

android {
    namespace = "app.bawk.voice"
    compileSdk = 36
    defaultConfig {
        applicationId = "app.bawk.voice"
        minSdk = 30
        targetSdk = 36
        versionCode = 2
        versionName = "1.1.0"
        // Use -Pabi=x86_64 to run on an emulator.
        ndk { abiFilters += (findProperty("abi") as String?) ?: "arm64-v8a" }
    }
    buildFeatures { compose = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    // A release key is read from the environment so it never enters the project.
    val keyFile = System.getenv("BAWK_KEYSTORE")
    if (keyFile != null) {
        signingConfigs.create("release") {
            storeFile = file(keyFile)
            storePassword = System.getenv("BAWK_KEYSTORE_PASSWORD")
            keyAlias = "bawk"
            keyPassword = System.getenv("BAWK_KEYSTORE_PASSWORD")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "keep.pro")
            signingConfig = signingConfigs.findByName("release")
        }
    }
    // The preview's model is read straight from the app file.
    androidResources { noCompress += "onnx" }
    // The speech engine's Java part needs only its own library and the runtime.
    packaging { jniLibs.excludes += listOf("**/libsherpa-onnx-c-api.so", "**/libsherpa-onnx-cxx-api.so") }
    lint { warningsAsErrors = false; abortOnError = true }
    testOptions {
        unitTests.isIncludeAndroidResources = true
        unitTests.isReturnDefaultValues = true
    }
}

kotlin { compilerOptions { jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17 } }

check(file("src/main/assets/preview/encoder.onnx").exists()) { "Run ./get-speech-engine.sh first" }

dependencies {
    implementation(project(":core"))
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.foundation)
    implementation(libs.compose.ui)
    implementation(libs.activity.compose)
    implementation(libs.coroutines.android)
    implementation(libs.okhttp)
    implementation(libs.commons.compress)
    implementation(files("libs/sherpa-onnx.aar")) // From ./get-speech-engine.sh, like the preview's model
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(libs.okhttp.mockwebserver)
}
