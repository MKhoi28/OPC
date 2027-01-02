package vn.edu.hcmut.traceon

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.math.abs
import org.json.JSONArray
import org.json.JSONObject

private const val KEEP_MS = 7 * 24 * 3600_000L
private const val LATEST = 10 // the model was measured on ten messages
private const val REPEAT_MS = 60_000L

/** A chat with new messages, and its latest ones, oldest first. */
data class Unchecked(val id: Long, val app: String, val name: String, val latest: List<Msg>)

/** An app posts a message again when its notification changes, sometimes with another time. */
fun isRepeat(a: Msg, b: Msg) = a.text == b.text && abs(a.timeMs - b.timeMs) < REPEAT_MS

/** Why a result alerts, as bits. A chat is warned about once for each reason, not for every message. */
fun alertKinds(r: Result): Int {
  val flags = r.links.flatMap { it.flags }
  return (if (r.risk >= ALERT_AT) 1 else 0) or
    (if ("app_download" in flags) 2 else 0) or
    (if ("blocklisted" in flags) 4 else 0)
}

/**
 * The chats and their messages of the last 7 days, in the app's own storage. In noBackupFilesDir:
 * Android copies the other folders to the subscriber's Google account.
 */
class MessageLog private constructor(context: Context) :
  SQLiteOpenHelper(context, File(context.noBackupFilesDir, "messages.db").path, null, 1) {

  init {
    setWriteAheadLoggingEnabled(false) // it would keep deleted text in a second file
  }

  override fun onConfigure(db: SQLiteDatabase) {
    db.rawQuery("PRAGMA secure_delete = ON", null).use { it.moveToFirst() }
    db.setForeignKeyConstraintsEnabled(true)
  }

  override fun onCreate(db: SQLiteDatabase) {
    // result: the last alert, or the last check if nothing alerted; oldest: the first message it is about
    db.execSQL(
      """CREATE TABLE chat (id INTEGER PRIMARY KEY AUTOINCREMENT, app TEXT NOT NULL, key TEXT NOT NULL, name TEXT NOT NULL,
        unchecked INTEGER NOT NULL DEFAULT 0, result TEXT, alert INTEGER NOT NULL DEFAULT 0, oldest INTEGER NOT NULL DEFAULT 0,
        warned INTEGER NOT NULL DEFAULT 0, warned_at INTEGER NOT NULL DEFAULT 0, UNIQUE (app, key))"""
    )
    db.execSQL("CREATE TABLE message (chat INTEGER NOT NULL REFERENCES chat ON DELETE CASCADE, time INTEGER NOT NULL, text TEXT NOT NULL)")
    db.execSQL("CREATE INDEX message_chat ON message (chat, time)")
  }

  override fun onUpgrade(db: SQLiteDatabase, from: Int, to: Int) = Unit

  /** Saves what is new since [since]. */
  fun add(chat: Chat, since: Long) = write { db ->
    val now = System.currentTimeMillis()
    dropOld(db, now)
    val wanted = chat.messages.filter { it.timeMs >= maxOf(since, now - KEEP_MS) }
    if (wanted.isEmpty()) return@write
    db.execSQL("INSERT OR IGNORE INTO chat (app, key, name) VALUES (?, ?, ?)", arrayOf(chat.app, chat.key, chat.name))
    db.execSQL("UPDATE chat SET name = ? WHERE app = ? AND key = ?", arrayOf(chat.name, chat.app, chat.key))
    val id = db.rawQuery("SELECT id FROM chat WHERE app = ? AND key = ?", arrayOf(chat.app, chat.key)).use {
      it.moveToFirst()
      it.getLong(0)
    }
    val known = messages(db, id, Int.MAX_VALUE).toMutableList()
    for (m in wanted) {
      if (known.any { isRepeat(it, m) }) continue
      db.execSQL("INSERT INTO message (chat, time, text) VALUES (?, ?, ?)", arrayOf<Any>(id, m.timeMs, m.text))
      db.execSQL("UPDATE chat SET unchecked = 1 WHERE id = ?", arrayOf(id))
      known += m
    }
  }

  fun unchecked(): List<Unchecked> = write { db ->
    dropOld(db, System.currentTimeMillis())
    db.rawQuery("SELECT id, app, name FROM chat WHERE unchecked = 1 ORDER BY id", null).use { rows ->
      rows.map { Unchecked(it.getLong(0), it.getString(1), it.getString(2), messages(db, it.getLong(0), LATEST)) }
    }
  }

  /** Saves a check's result, null if it failed. True if the subscriber must be warned: it alerts for a reason they weren't told yet. */
  fun judge(chat: Unchecked, r: Result?): Boolean = write { db ->
    val id = chat.id
    val row = db.rawQuery("SELECT alert, warned FROM chat WHERE id = ?", arrayOf("$id")).use {
      if (it.moveToFirst()) Pair(it.getInt(0) == 1, it.getInt(1)) else null
    } ?: return@write false // deleted while the analyzer ran
    val (alerted, warned) = row
    val values = ContentValues()
    values.put("unchecked", 0)
    if (r != null && (r.alert || !alerted)) {
      values.put("result", json(r).toString())
      values.put("alert", r.alert)
      values.put("oldest", chat.latest.first().timeMs)
    }
    val kinds = r?.let(::alertKinds) ?: 0
    val new = kinds and warned.inv() != 0
    if (new) {
      values.put("warned", kinds or warned)
      values.put("warned_at", System.currentTimeMillis())
    }
    db.update("chat", values, "id = ?", arrayOf("$id"))
    new
  }

  /** For the page: every chat, the newest first. */
  fun chats(): JSONArray = write { db ->
    dropOld(db, System.currentTimeMillis())
    val sql = """SELECT c.id, c.app, c.name, c.result, m.time, m.text FROM chat c JOIN message m ON m.rowid =
      (SELECT rowid FROM message WHERE chat = c.id ORDER BY time DESC, rowid DESC LIMIT 1) ORDER BY m.time DESC"""
    JSONArray(
      db.rawQuery(sql, null).use { rows ->
        rows.map {
          JSONObject()
            .put("id", it.getLong(0))
            .put("app", MessageGuard.appName(it.getString(1)))
            .put("name", it.getString(2))
            .put("result", it.getString(3)?.let(::JSONObject) ?: JSONObject.NULL)
            .put("at", it.getLong(4) / 1000)
            .put("last", it.getString(5))
        }
      }
    )
  }

  /** For the page: one chat's messages, oldest first. */
  fun messages(id: Long): JSONArray =
    JSONArray(messages(readableDatabase, id, Int.MAX_VALUE).map { JSONObject().put("text", it.text).put("at", it.timeMs / 1000) })

  fun clear() = write { db -> db.delete("chat", null, null) }

  fun dropOld() = write { db -> dropOld(db, System.currentTimeMillis()) }

  private fun dropOld(db: SQLiteDatabase, now: Long) {
    val limit = arrayOf("${now - KEEP_MS}")
    db.delete("message", "time < ?", limit)
    db.delete("chat", "id NOT IN (SELECT chat FROM message)", null)
    // a result quotes its messages, so it goes when the first of them does
    db.execSQL("UPDATE chat SET result = NULL, alert = 0 WHERE oldest < ?", limit)
    db.execSQL("UPDATE chat SET warned = 0 WHERE warned_at < ?", limit)
  }

  private fun messages(db: SQLiteDatabase, id: Long, limit: Int): List<Msg> =
    db.rawQuery("SELECT text, time FROM message WHERE chat = ? ORDER BY time DESC, rowid DESC LIMIT $limit", arrayOf("$id"))
      .use { rows -> rows.map { Msg(it.getString(0), it.getLong(1)) } }
      .reversed()

  private fun json(r: Result) = JSONObject()
    .put("alert", r.alert)
    .put("risk", r.risk)
    .put("reasons", reasonsJson(r.reasons))
    .put("asks", r.asks)
    .put("links", JSONArray(r.links.map(::linkJson)))

  private fun <T> Cursor.map(read: (Cursor) -> T): List<T> = buildList { while (moveToNext()) add(read(this@map)) }

  private fun <T> write(work: (SQLiteDatabase) -> T): T {
    val db = writableDatabase
    db.beginTransaction()
    try {
      return work(db).also { db.setTransactionSuccessful() }
    } finally {
      db.endTransaction()
    }
  }

  companion object {
    @Volatile private var shared: MessageLog? = null

    fun get(context: Context): MessageLog = shared ?: synchronized(this) {
      shared ?: MessageLog(context.applicationContext).also { shared = it }
    }
  }
}

/** Deletes old messages once a day, also when the guard is off and the app is never opened. */
class LogCleaner : JobService() {
  override fun onStartJob(job: JobParameters): Boolean {
    Thread {
      MessageLog.get(this).dropOld()
      jobFinished(job, false)
    }.start()
    return true
  }

  override fun onStopJob(job: JobParameters) = true

  companion object {
    private const val ID = 1

    fun schedule(context: Context) {
      val jobs = context.getSystemService(JobScheduler::class.java)
      if (jobs.getPendingJob(ID) != null) return
      jobs.schedule(
        JobInfo.Builder(ID, ComponentName(context, LogCleaner::class.java))
          .setPeriodic(TimeUnit.DAYS.toMillis(1))
          .setPersisted(true)
          .build()
      )
    }
  }
}
