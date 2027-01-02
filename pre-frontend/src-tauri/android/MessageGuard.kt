package vn.edu.hcmut.traceon

import android.app.Notification
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.provider.Telephony
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import androidx.core.app.NotificationChannelCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import java.util.concurrent.Executors

/** What one notification says: new and old messages that someone sent to the subscriber. */
data class Chat(val app: String, val key: String, val name: String, val messages: List<Msg>)

/**
 * Reads SMS, Zalo and Messenger notifications, checks each chat on the phone and warns about scams
 * (SPEC-msg-guard). Runs without the page. Messages are never sent anywhere or written to logcat.
 */
class MessageGuard : NotificationListenerService() {
  private val worker = Executors.newSingleThreadExecutor() // the analyzer is too slow for the UI thread

  /** Android starts us at boot and after an update too: read what arrived in between. */
  override fun onListenerConnected() {
    running = true
    LogCleaner.schedule(this)
    if (!GuardSettings(this).enabled) return requestUnbind()
    activeNotifications?.forEach(::take)
    worker.execute(::checkNew) // Android may have stopped us in the middle of a check
  }

  override fun onNotificationPosted(posted: StatusBarNotification) = take(posted)

  override fun onListenerDisconnected() {
    running = false
  }

  override fun onDestroy() {
    running = false
    worker.shutdown()
    super.onDestroy()
  }

  private fun take(posted: StatusBarNotification) {
    if (!GuardSettings(this).enabled) return requestUnbind() // just switched off
    val chat = read(posted) ?: return
    worker.execute {
      val settings = GuardSettings(this)
      if (settings.enabled) MessageLog.get(this).add(chat, settings.since)
      checkNew()
    }
  }

  private fun checkNew() {
    val settings = GuardSettings(this)
    val log = MessageLog.get(this)
    if (!settings.enabled) return
    for (chat in log.unchecked()) {
      val result = try {
        LocalAnalyzer.get(applicationContext).analyze(chat.latest)
      } catch (e: RuntimeException) {
        null // or this message would stop the guard again at every start
      }
      if (!settings.enabled) return // switched off meanwhile
      if (log.judge(chat, result)) warn(chat)
    }
  }

  /** Null unless [posted] is a one-to-one chat in an app we may read. */
  private fun read(posted: StatusBarNotification): Chat? {
    val n = posted.notification
    val app = posted.packageName
    if (app !in apps(this) || n.flags and Notification.FLAG_GROUP_SUMMARY != 0) return null
    val style = NotificationCompat.MessagingStyle.extractMessagingStyleFromNotification(n)
    // these apps also post calls, offers and reminders
    if (style == null && n.category != Notification.CATEGORY_MESSAGE) return null
    if (style?.isGroupConversation == true || n.extras.getBoolean(NotificationCompat.EXTRA_IS_GROUP_CONVERSATION)) return null

    val title = n.extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()
    val messages: List<Msg>
    var name = title
    if (style != null) {
      val received = style.messages.filter { it.person != null } // without one, the subscriber wrote it
      name = received.lastOrNull()?.person?.name?.toString() ?: title
      messages = received.map { Msg(it.text?.toString().orEmpty(), it.timestamp) }
    } else {
      // shortcut: Zalo doesn't say which chats are groups, so its group chats are read too
      val text = n.extras.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: n.extras.getCharSequence(Notification.EXTRA_TEXT)
      messages = listOf(Msg(text?.toString().orEmpty(), if (n.`when` > 0) n.`when` else posted.postTime))
    }
    val kept = messages.filter { it.text.isNotBlank() }
    if (name.isNullOrBlank() || kept.isEmpty()) return null
    return Chat(app, NotificationCompat.getShortcutId(n) ?: name, name, kept)
  }

  private fun warn(chat: Unchecked) {
    val manager = NotificationManagerCompat.from(this)
    createChannel(manager)
    val open = PendingIntent.getActivity(
      this,
      chat.id.toInt(),
      Intent(this, MainActivity::class.java).putExtra(OPEN_CHAT, chat.id),
      PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )
    fun warning(title: String) = NotificationCompat.Builder(this, CHANNEL)
      .setSmallIcon(R.drawable.ic_scam)
      .setColor(0xFFF43F5E.toInt())
      .setContentTitle(title)
      .setContentText(ADVICE)
      .setStyle(NotificationCompat.BigTextStyle().bigText(ADVICE))
      .setPriority(NotificationCompat.PRIORITY_HIGH) // for Android 7, which has no channels
      .setDefaults(NotificationCompat.DEFAULT_ALL)
      .setContentIntent(open)
      .setAutoCancel(true)
    val locked = warning("Một tin nhắn có dấu hiệu lừa đảo").build() // no name on the lock screen
    try {
      manager.notify(TAG, chat.id.toInt(), warning("${appName(chat.app)}: tin nhắn từ ${chat.name} có dấu hiệu lừa đảo").setPublicVersion(locked).build())
    } catch (e: SecurityException) {
      // not allowed to notify: the page asks for it, and shows the warning in its list
    }
  }

  companion object {
    /** Whether Android has started us. Some phones (Xiaomi's Autostart) don't, although we may read. */
    @Volatile var running = false
      private set

    const val OPEN_CHAT = "chat"
    const val CHANNEL = "scam_messages"
    private const val TAG = "scam_message"
    private const val ADVICE = "Đừng chuyển tiền, đừng mở liên kết và đừng đọc mã OTP cho ai."
    private const val ZALO = "com.zing.zalo"
    private const val MESSENGER = "com.facebook.orca"

    /** SMS comes through whichever app the subscriber chose for it. */
    private fun apps(context: Context): Set<String> = buildSet {
      add(ZALO)
      add(MESSENGER)
      Telephony.Sms.getDefaultSmsPackage(context)?.let(::add)
      // for tests: adb shell cmd notification post -S messaging ...
      if (context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0) add("com.android.shell")
    }

    fun appName(app: String) = when (app) {
      ZALO -> "Zalo"
      MESSENGER -> "Messenger"
      else -> "SMS"
    }

    fun component(context: Context) = ComponentName(context, MessageGuard::class.java)

    fun createChannel(manager: NotificationManagerCompat) = manager.createNotificationChannel(
      NotificationChannelCompat.Builder(CHANNEL, NotificationManagerCompat.IMPORTANCE_HIGH)
        .setName("Cảnh báo tin nhắn lừa đảo")
        .setVibrationEnabled(true)
        .build()
    )
  }
}

/** The subscriber's choices, kept where the service can read them without the page. */
class GuardSettings(context: Context) {
  private val stored = context.getSharedPreferences("message_guard", Context.MODE_PRIVATE)

  /** The subscriber's consent. Messages from before it are never read. */
  var enabled: Boolean
    get() = stored.getBoolean("enabled", false)
    set(on) {
      if (on && !enabled) since = System.currentTimeMillis()
      stored.edit().putBoolean("enabled", on).apply()
    }

  /** Older messages are ignored: an app repeats a chat's earlier messages in each notification. */
  var since: Long
    get() = stored.getLong("since", 0)
    set(time) = stored.edit().putLong("since", time).apply()

  /** Android shows its question about notifications only once or twice. */
  var askedToNotify: Boolean
    get() = stored.getBoolean("asked_to_notify", false)
    set(asked) = stored.edit().putBoolean("asked_to_notify", asked).apply()
}
