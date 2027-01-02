use std::{env, fs, path::Path};

/// The Android project is generated and not in git, so every build makes these changes to it:
/// (file under gen/android/app/src/main, the text to find, what to put in its place).
const ANDROID: [(&str, &str, &str); 8] = [
    // Android drops the scam warning's vibration without this
    (
        "AndroidManifest.xml",
        "    <application",
        "    <uses-permission android:name=\"android.permission.VIBRATE\" />\n    <application",
    ),
    // "Chụp ảnh" opens the gallery if the app can't see that there is a camera app
    (
        "AndroidManifest.xml",
        "    <application",
        "    <queries><intent><action android:name=\"android.media.action.IMAGE_CAPTURE\" /></intent></queries>\n    <application",
    ),
    // reads images on the phone (ImageCheck.kt). ML Kit brings its models along; Google Play services
    // downloads the live scanner the first time it is used
    (
        "../../build.gradle.kts",
        "dependencies {",
        "dependencies {\n    implementation(\"com.google.mlkit:text-recognition:16.0.1\")\n    implementation(\"com.google.mlkit:barcode-scanning:17.3.0\")\n    implementation(\"com.google.android.gms:play-services-code-scanner:16.1.0\")",
    ),
    // Android 13 asks the subscriber before we may show a warning (MessageGuard.kt)
    (
        "AndroidManifest.xml",
        "    <application",
        "    <uses-permission android:name=\"android.permission.POST_NOTIFICATIONS\" />\n    <application",
    ),
    // LogCleaner keeps running after the phone restarts
    (
        "AndroidManifest.xml",
        "    <application",
        "    <uses-permission android:name=\"android.permission.RECEIVE_BOOT_COMPLETED\" />\n    <application",
    ),
    ("AndroidManifest.xml", "    </application>", SERVICES),
    // the launch screen
    ("res/values/themes.xml", "        <!-- Customize", LAUNCH),
    ("res/values-night/themes.xml", "        <!-- Customize", LAUNCH),
];
const LAUNCH: &str =
    "        <item name=\"android:windowBackground\">#0f1b3d</item>\n        <!-- Customize";
/// Only Android itself can start these: each needs a permission that no app can get.
const SERVICES: &str = r#"        <service
            android:name=".MessageGuard"
            android:label="@string/app_name"
            android:permission="android.permission.BIND_NOTIFICATION_LISTENER_SERVICE"
            android:exported="true">
            <intent-filter>
                <action android:name="android.service.notification.NotificationListenerService" />
            </intent-filter>
        </service>
        <service android:name=".LogCleaner" android:permission="android.permission.BIND_JOB_SERVICE" android:exported="true" />
    </application>"#;

fn main() {
    if env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("android") {
        complete_android_project();
    }
    tauri_build::build()
}

fn complete_android_project() {
    let copies = [
        ("android/Alarm.kt", "main/java/vn/edu/hcmut/traceon/Alarm.kt"),
        ("android/ImageCheck.kt", "main/java/vn/edu/hcmut/traceon/ImageCheck.kt"),
        ("android/MainActivity.kt", "main/java/vn/edu/hcmut/traceon/MainActivity.kt"),
        ("android/MessageGuard.kt", "main/java/vn/edu/hcmut/traceon/MessageGuard.kt"),
        ("android/MessageLog.kt", "main/java/vn/edu/hcmut/traceon/MessageLog.kt"),
        ("android/MessagePage.kt", "main/java/vn/edu/hcmut/traceon/MessagePage.kt"),
        ("android/ic_scam.xml", "main/res/drawable/ic_scam.xml"),
        ("android/VietQr.kt", "main/java/vn/edu/hcmut/traceon/VietQr.kt"),
        ("android/MessageAnalyzer.kt", "main/java/vn/edu/hcmut/traceon/MessageAnalyzer.kt"),
        ("android/test/MessageAnalyzerTest.kt", "test/java/vn/edu/hcmut/traceon/MessageAnalyzerTest.kt"),
        ("android/test/ImageCheckTest.kt", "test/java/vn/edu/hcmut/traceon/ImageCheckTest.kt"),
        ("android/test/MessageGuardTest.kt", "test/java/vn/edu/hcmut/traceon/MessageGuardTest.kt"),
        ("android/generated/model.bin", "main/assets/model.bin"),
        ("android/generated/links.tsv", "main/assets/links.tsv"),
    ];
    for (from, to) in copies {
        let to = format!("gen/android/app/src/{to}");
        println!("cargo:rerun-if-changed={from}");
        println!("cargo:rerun-if-changed={to}");
        assert!(fs::exists(from).unwrap(), "{from} is missing: run `python -m msg_check.phone` in the repo root");
        fs::create_dir_all(Path::new(&to).parent().unwrap()).unwrap();
        fs::copy(from, &to).expect("run `pnpm tauri android init` first");
    }
    let tables = fs::read_to_string("android/generated/links.tsv").unwrap();
    assert!(tables.contains("\nmoney\t"), "android/generated is too old for this code: get it again, or run `python -m msg_check.phone`");
    for (file, find, put) in ANDROID {
        let path = format!("gen/android/app/src/main/{file}");
        println!("cargo:rerun-if-changed={path}");
        let text = fs::read_to_string(&path).expect("run `pnpm tauri android init` first");
        let added = put.strip_suffix(find).unwrap_or(put);
        if text.contains(added.trim()) {
            continue;
        }
        assert!(text.contains(find), "{path} has changed: update build.rs");
        fs::write(&path, text.replacen(find, put, 1)).expect("could not write the Android project");
    }
}
