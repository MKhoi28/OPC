package vn.edu.hcmut.traceon

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.webkit.WebView
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge

class MainActivity : TauriActivity() {
  private val messages by lazy { MessagePage(this) }
  private var page: WebView? = null

  /** What the page can ask of the phone: its speaker (alarm.ts), image check (api.ts) and message guard (messages.ts). */
  override fun onWebViewCreate(webView: WebView) {
    page = webView
    webView.addJavascriptInterface(Alarm(applicationContext), "TraceOnAlarm")
    webView.addJavascriptInterface(ImageCheck(webView), "TraceOnImageCheck")
    webView.addJavascriptInterface(messages, "TraceOnMessages")
  }

  override fun onCreate(savedInstanceState: Bundle?) {
    // light status bar icons on our dark pages, also when the phone is in light mode
    val dark = SystemBarStyle.dark(Color.TRANSPARENT)
    enableEdgeToEdge(dark, dark)
    if (savedInstanceState == null) openChat(intent)
    super.onCreate(savedInstanceState)
  }

  override fun onNewIntent(intent: Intent) {
    super.onNewIntent(intent)
    openChat(intent)
    page?.evaluateJavascript("window.traceonOpenChat?.()", null)
  }

  /** A tapped warning opens its chat; coming back from the recent apps doesn't. */
  private fun openChat(intent: Intent) {
    val id = intent.getLongExtra(MessageGuard.OPEN_CHAT, -1)
    if (id >= 0 && intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY == 0) messages.opened = id
  }
}
