import java.util.Properties

plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
    id("com.google.gms.google-services")
}

// Imzolash kalitlari android/key.properties (client) va
// android/key.driver.properties (driver) dan o'qiladi.
//
// Fayllar git ga TUSHMAYDI (.gitignore), chunki ichida parol bor. Shuning
// uchun ular yo'q bo'lishi ham mumkin — masalan boshqa mashinada yoki toza
// klonda. Bunday holda reliz debug kaliti bilan imzolanadi:
// `flutter build apk --release` ishlashda davom etadi, faqat Google Play
// bunday buildni qabul qilmaydi.
fun loadKeystoreProps(name: String): Properties? {
    val file = rootProject.file(name)
    if (!file.exists()) return null
    val props = Properties().apply {
        file.inputStream().use { load(it) }
    }
    return if (props.getProperty("storeFile") != null) props else null
}

val clientKeystoreProps = loadKeystoreProps("key.properties")
val driverKeystoreProps = loadKeystoreProps("key.driver.properties") ?: clientKeystoreProps

android {
    namespace = "uz.movexgo.app"
    compileSdk = flutter.compileSdkVersion
    // ndkVersion ataylab ko'rsatilmagan.
    //
    // Uni yozib qo'yish AGP'ni NDK'ni (2.5 GB) yuklab olishga majbur qiladi,
    // holbuki loyihadagi 10 ta android-plaginning birortasida ham native
    // C/C++ kodi yo'q — hammasi tayyor .so yoki faqat Kotlin/Java.
    //
    // Agar kelajakda native kodli plagin qo'shilsa, yig'ilish "NDK not
    // configured" deb aniq aytadi — o'shanda qatorni qaytaring:
    //     ndkVersion = flutter.ndkVersion

    compileOptions {
        // flutter_local_notifications (push на открытом приложении) требует
        // java.time на старых Android — desugaring.
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_11.toString()
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "uz.movexgo.app"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        // Android 8.0 (API 26). Yandex xaritalarining 4.19 versiyasi 26 dan
        // pastini qo'llab-quvvatlamaydi, u esa 16 KB sahifalar uchun kerak —
        // Google Play 4 KB li kutubxona bilan relizni qabul qilmaydi.
        //
        // Narxi: Android 7.x dagi telefonlar ilovani ko'rmaydi. Bu 2017 yilgi
        // versiya, ulushi juda kichik.
        minSdk = 26
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    // Два приложения из одного кода (21.11.2026): клиент и водитель/владелец
    // техники. В магазинах это разные приложения — свой applicationId и
    // название. Код, вход, сеть и переводы общие; ветвление — appFlavor
    // в lib/core/app_flavor.dart. Без --flavor собирается client
    // (default-flavor в pubspec.yaml).
    signingConfigs {
        if (clientKeystoreProps != null) {
            create("releaseClient") {
                storeFile = file(clientKeystoreProps.getProperty("storeFile"))
                storePassword = clientKeystoreProps.getProperty("storePassword")
                keyAlias = clientKeystoreProps.getProperty("keyAlias")
                keyPassword = clientKeystoreProps.getProperty("keyPassword")
            }
        }
        if (driverKeystoreProps != null) {
            create("releaseDriver") {
                storeFile = file(driverKeystoreProps.getProperty("storeFile"))
                storePassword = driverKeystoreProps.getProperty("storePassword")
                keyAlias = driverKeystoreProps.getProperty("keyAlias")
                keyPassword = driverKeystoreProps.getProperty("keyPassword")
            }
        }
    }

    flavorDimensions += "app"
    productFlavors {
        create("client") {
            dimension = "app"
            applicationId = "uz.movexgo.app"
            resValue("string", "app_name", "MoveXgo")
            signingConfig = if (clientKeystoreProps != null) {
                signingConfigs.getByName("releaseClient")
            } else {
                signingConfigs.getByName("debug")
            }
        }
        create("driver") {
            dimension = "app"
            applicationId = "uz.movexgo.driver"
            resValue("string", "app_name", "MoveX GO Driver")
            signingConfig = if (driverKeystoreProps != null) {
                signingConfigs.getByName("releaseDriver")
            } else {
                signingConfigs.getByName("debug")
            }
        }
    }

    buildTypes {
        getByName("debug") {
            signingConfig = signingConfigs.getByName("debug")
        }
        release {
            // Signing config har bir flavor da o'rnatiladi (releaseClient /
            // releaseDriver).
        }
    }
}

flutter {
    source = "../.."
}
dependencies {
    implementation("com.yandex.android:maps.mobile:4.19.0-full")
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
    // Sovrinli o'yin: kod taklif havolasidan (movexgo.uz/r/KOD → Google Play
    // &referrer=ref=KOD) ilovaga o'tadi. MainActivity «movex/referrer».
    implementation("com.android.installreferrer:installreferrer:2.2")
}