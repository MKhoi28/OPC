package vn.edu.hcmut.traceon

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.webkit.JavascriptInterface
import androidx.core.app.NotificationManagerCompat
import org.json.JSONObject

/** What the page's "Tin nhắn" tab can ask of MessageGuard (src/phone/messages.ts). */
class MessagePage(private val activity: Activity) {
  private val settings = GuardSettings(activity)
  private val log get() = MessageLog.get(activity)

  /** The chat of a tapped warning, until the page opens it. */
  @Volatile var opened: Long? = null

  init {
    LogCleaner.schedule(activity) // "Force stop" in Android's settings cancels it
  }

  @JavascriptInterface
  fun state(): String {
    val manager = NotificationManagerCompat.from(activity)
    MessageGuard.createChannel(manager)
    val muted = manager.getNotificationChannelCompat(MessageGuard.CHANNEL)?.importance == NotificationManagerCompat.IMPORTANCE_NONE
    return JSONObject()
      .put("enabled", settings.enabled)
      .put("canRead", activity.packageName in NotificationManagerCompat.getEnabledListenerPackages(activity))
      .put("running", MessageGuard.running)
      .put("canWarn", manager.areNotificationsEnabled() && !muted)
      .put("mayBeRestricted", Build.VERSION.SDK_INT >= 33) // Android blocks the permission for apps from an APK file
      .toString()
  }

  @JavascriptInterface
  fun setEnabled(on: Boolean) {
    settings.enabled = on
    if (on) restart() // off: MessageGuard looks at this before it reads anything, and then disconnects
  }

  /** Starts a listener that the phone has stopped, for example after an update. */
  @JavascriptInterface
  fun restart() {
    val guard = MessageGuard.component(activity)
    // requestRebind only undoes requestUnbind: alone it does nothing for a listener that was killed
    if (Build.VERSION.SDK_INT >= 34) NotificationListenerService.requestUnbind(guard)
    NotificationListenerService.requestRebind(guard)
  }

  @JavascriptInterface
  fun askToRead() {
    val name = MessageGuard.component(activity).flattenToString()
    val direct = Intent("android.settings.NOTIFICATION_LISTENER_DETAIL_SETTINGS") // Android 11
      .putExtra("android.provider.extra.NOTIFICATION_LISTENER_COMPONENT_NAME", name)
    open(direct) || open(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
  }

  @JavascriptInterface
  fun askToWarn() {
    val permission = Manifest.permission.POST_NOTIFICATIONS
    if (Build.VERSION.SDK_INT >= 33 && !settings.askedToNotify && activity.checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) {
      settings.askedToNotify = true
      activity.runOnUiThread { activity.requestPermissions(arrayOf(permission), 0) }
      return
    }
    open(Intent("android.settings.APP_NOTIFICATION_SETTINGS").putExtra("android.provider.extra.APP_PACKAGE", activity.packageName)) || openAppInfo()
  }

  @JavascriptInterface
  fun openAppInfo(): Boolean = open(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", activity.packageName, null)))

  @JavascriptInterface fun chats(): String = log.chats().toString()

  @JavascriptInterface fun messages(id: Int): String = log.messages(id.toLong()).toString()

  @JavascriptInterface
  fun clear() {
    settings.since = System.currentTimeMillis() // or the next notification brings them back
    log.clear()
    NotificationManagerCompat.from(activity).cancelAll()
  }

  /** -1 if no warning was tapped. */
  @JavascriptInterface
  fun takeOpened(): Int = (opened ?: -1).toInt().also { opened = null }

  private fun open(intent: Intent): Boolean = try {
    activity.startActivity(intent)
    true
  } catch (e: Exception) { // this phone has no such settings page
    false
  }
}
