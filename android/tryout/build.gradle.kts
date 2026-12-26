// Uses the finished app from the outside, the way a person does. Run it with ./try.sh.
plugins {
    alias(libs.plugins.android.test)
    alias(libs.plugins.kotlin.android)
}

android {
    namespace = "app.bawk.tryout"
    compileSdk = 36
    defaultConfig {
        minSdk = 30
        targetSdk = 36
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    targetProjectPath = ":app"
    sourceSets["main"].assets.srcDir("../core/src/test/resources")
    // The tests run in their own process, so the app stays exactly as it is installed.
    experimentalProperties["android.experimental.self-instrumenting"] = true
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin { compilerOptions { jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17 } }

dependencies {
    implementation(project(":core"))
    implementation(libs.junit)
    implementation(libs.test.runner)
    implementation(libs.test.junit)
    implementation(libs.uiautomator)
}
