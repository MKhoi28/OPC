package vn.edu.hcmut.traceon

import android.graphics.Color
import android.os.Bundle
import android.webkit.WebView
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge

class MainActivity : TauriActivity() {
  /** What the page can ask of the phone: its speaker (alarm.ts) and its image check (api.ts). */
  override fun onWebViewCreate(webView: WebView) {
    webView.addJavascriptInterface(Alarm(applicationContext), "TraceOnAlarm")
    webView.addJavascriptInterface(ImageCheck(webView), "TraceOnImageCheck")
  }

  override fun onCreate(savedInstanceState: Bundle?) {
    // light status bar icons on our dark pages, also when the phone is in light mode
    val dark = SystemBarStyle.dark(Color.TRANSPARENT)
    enableEdgeToEdge(dark, dark)
    super.onCreate(savedInstanceState)
  }
}
