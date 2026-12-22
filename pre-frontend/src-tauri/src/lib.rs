// The app is the web pages: they talk to the live_app server directly, so there are no commands
// and no capabilities here. Which page opens where is in tauri.conf.json (desktop) and
// tauri.android.conf.json / tauri.ios.conf.json (phones).
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("could not start TraceOn");
}
