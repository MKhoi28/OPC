use std::{env, fs, path::Path};

/// The Android project is generated and not in git, so every build makes these changes to it:
/// (file under gen/android/app/src/main, the text to find, what to put in its place).
const ANDROID: [(&str, &str, &str); 6] = [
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
    // light status bar icons on our dark pages, also when the phone is in light mode
    (
        "java/vn/edu/hcmut/traceon/MainActivity.kt",
        "    enableEdgeToEdge()",
        "    val dark = androidx.activity.SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)\n    enableEdgeToEdge(dark, dark)",
    ),
    // lets the page play the warning on the phone's own speaker
    (
        "java/vn/edu/hcmut/traceon/MainActivity.kt",
        "class MainActivity : TauriActivity() {",
        "class MainActivity : TauriActivity() {\n  override fun onWebViewCreate(webView: android.webkit.WebView) {\n    webView.addJavascriptInterface(Alarm(applicationContext), \"TraceOnAlarm\")\n  }\n",
    ),
    // the launch screen
    ("res/values/themes.xml", "        <!-- Customize", LAUNCH),
    ("res/values-night/themes.xml", "        <!-- Customize", LAUNCH),
];
const LAUNCH: &str =
    "        <item name=\"android:windowBackground\">#0f1b3d</item>\n        <!-- Customize";

fn main() {
    if env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("android") {
        complete_android_project();
    }
    tauri_build::build()
}

fn complete_android_project() {
    let copies = [
        ("android/Alarm.kt", "main/java/vn/edu/hcmut/traceon/Alarm.kt"),
        ("android/MessageAnalyzer.kt", "main/java/vn/edu/hcmut/traceon/MessageAnalyzer.kt"),
        ("android/test/MessageAnalyzerTest.kt", "test/java/vn/edu/hcmut/traceon/MessageAnalyzerTest.kt"),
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
