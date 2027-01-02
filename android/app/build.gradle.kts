// SPDX-License-Identifier: GPL-3.0-or-later
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "org.libercanticorum.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "org.libercanticorum.app"
        minSdk = 26
        targetSdk = 34      // 35 wymusza rysowanie pod paskami systemu (Android 15) – na razie bez tego
        versionCode = 22
        versionName = "0.16.1"
    }

    // Stały klucz wersji testowej z GitHuba (ścieżka w LC_DEBUG_KEYSTORE), żeby kolejne wersje
    // instalowały się na poprzednią. Bez tej zmiennej – zwykły klucz testowy komputera.
    System.getenv("LC_DEBUG_KEYSTORE")?.let { sciezka ->
        signingConfigs.getByName("debug") {
            storeFile = file(sciezka)
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation(project(":core"))
    // Material 3 (wygląd) i AppCompat – biblioteki Google na licencji Apache 2.0, bez uprawnień i bez usług Google Play
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.drawerlayout:drawerlayout:1.2.0")      // panele boczne w oknie nut (Apache 2.0)
}
