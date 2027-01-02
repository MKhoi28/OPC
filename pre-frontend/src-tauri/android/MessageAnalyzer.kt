package vn.edu.hcmut.traceon

import android.content.Context
import java.io.InputStream
import java.net.IDN
import java.nio.ByteBuffer
import java.text.Normalizer
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

data class Msg(val text: String, val timeMs: Long)
data class Reason(val phrase: String, val score: Float)
data class LinkCheck(val url: String, val host: String, val flags: List<String>)
data class Result(
  val risk: Int, // 0..100
  val alert: Boolean, // risk >= 75, or a link flag that alerts on its own
  val reasons: List<Reason>,
  val links: List<LinkCheck>,
  val asks: Boolean, // a person asks for money or a code: worth a call, but not an alert
)

const val ALERT_AT = 75
val ALERTING = setOf("blocklisted", "app_download") // link flags that alert on their own

interface MessageAnalyzer {
  /** One chat's latest messages, oldest first. Never uses the network, never logs. */
  fun analyze(messages: List<Msg>): Result
}

/**
 * msg_check/phone.py in Kotlin (SPEC-msg-guard): same model, same link rules, same answers.
 * [model] and [rules] are the files that `python -m msg_check.phone` writes; build.rs puts them in
 * the app's assets. Safe to call from any thread.
 */
class LocalAnalyzer(model: InputStream, rules: InputStream) : MessageAnalyzer {
  private val text = TextModel(ByteBuffer.wrap(model.use { it.readBytes() }))
  private val tables = rules.bufferedReader().useLines { lines ->
    lines.map { it.split('\t') }.groupBy({ it[0] }, { it.drop(1) })
  }
  private val links = LinkRules(tables)
  private val english = tables.getValue("english").map { it[0] }.toSet()
  private val money = tables.getValue("money")[0].map(::Regex) // with and without accents
  private val code = tables.getValue("code")[0].map(::Regex)
  private val hasCode = Regex(tables.getValue("has_code")[0][0])
  private val company = Regex(tables.getValue("company")[0][0])
  private val banks = tables.getValue("bank").associate { (bin, name) -> bin to name }

  override fun analyze(messages: List<Msg>): Result {
    val joined = messages.joinToString("\n") { it.text }
    val scored = if (words(joined).size >= MIN_WORDS) scoreText(joined) else null
    val (risk, reasons) = scored ?: Pair(0, emptyList())
    val found = checkLinks(joined)
    val alert = risk >= ALERT_AT || found.any { l -> l.flags.any { it in ALERTING } }
    return Result(risk, alert, reasons, found, messages.any { asks(it.text) })
  }

  /** For ImageCheck: (risk, reasons) of a text of any length; null if it is English. */
  fun scoreText(text: String): Pair<Int, List<Reason>>? = if (isEnglish(text)) null else this.text.score(text)

  /** text.py's asks. */
  fun asks(message: String): Boolean {
    val line = words(Normalizer.normalize(message, Normalizer.Form.NFC).lowercase()).joinToString(" ")
    val bare = plain(line)
    if (company.containsMatchIn(bare)) return false
    val i = if (bare == line) 1 else 0
    return money[i].containsMatchIn(line) || (!hasCode.containsMatchIn(line) && code[i].containsMatchIn(line))
  }

  fun checkLinks(text: String): List<LinkCheck> = links.find(text).map(links::check)

  /** Null if [text] isn't just one web address. */
  fun checkLink(text: String): LinkCheck? = if (links.isLink(text)) links.check(text) else null

  fun bank(bin: String): String = banks[bin] ?: "?"

  /** The model only learned Vietnamese, so its score for English text means nothing. */
  private fun isEnglish(text: String): Boolean {
    val words = WORD.findAll(text.lowercase()).map { it.value }.toList()
    return words.count { it in english } > max(words.count { plain(it) != it }.toDouble(), 0.08 * words.size)
  }

  companion object {
    private const val MIN_WORDS = 8 // the same as in phone.py
    private val WORD = Regex("[\\p{L}\\p{N}_]+")

    @Volatile private var shared: LocalAnalyzer? = null

    /** The app's one analyzer. The first call loads the model, so don't make it on the UI thread. */
    fun get(context: Context): LocalAnalyzer = shared ?: synchronized(this) {
      shared ?: LocalAnalyzer(context.assets.open("model.bin"), context.assets.open("links.tsv")).also { shared = it }
    }
  }
}

private val GAP = Regex("[\\s\\p{Z}]+")

private fun words(text: String) = text.split(GAP).filter { it.isNotEmpty() }

private val ACCENTS = Regex("[\\u0300-\\u036f]")

/** Lower case, no accents: scam SMS often have none. */
private fun plain(text: String) =
  ACCENTS.replace(Normalizer.normalize(text.lowercase().replace('đ', 'd'), Normalizer.Form.NFD), "")

/** scikit-learn's TfidfVectorizer(char_wb, 2-5, sublinear) and LogisticRegression, already trained. */
private class TextModel(file: ByteBuffer) {
  private val size = file.getInt()
  private val bias = file.getDouble()
  private val keys = LongArray(size) { file.getLong() }
  private val idf = FloatArray(size) { file.getFloat() }
  private val coef = FloatArray(size) { file.getFloat() }

  /** (risk 0-100, the phrases that raise it most, strongest first). */
  fun score(text: String): Pair<Int, List<Reason>> {
    val words = words(text)
    val grams = words.map(::grams)
    val counts = HashMap<Int, Int>()
    for (g in grams) for (i in g) counts.merge(i, 1, Int::plus)
    var dot = 0.0
    var square = 0.0
    for ((i, n) in counts) {
      dot += weight(n) * idf[i] * coef[i]
      square += (weight(n) * idf[i]).let { it * it }
    }
    val logOdds = logOdds(dot, square)

    // how far the log-odds fall without each phrase; only the phrase's own n-grams change
    val drops = List(max(1, words.size - PHRASE_WORDS + 1)) { start ->
      val gone = HashMap<Int, Int>()
      for (k in start until min(words.size, start + PHRASE_WORDS)) for (i in grams[k]) gone.merge(i, 1, Int::plus)
      var d = dot
      var s = square
      for ((i, n) in gone) {
        val before = weight(counts.getValue(i)) * idf[i]
        val after = weight(counts.getValue(i) - n) * idf[i]
        d += (after - before) * coef[i]
        s += after * after - before * before
      }
      logOdds - logOdds(d, s)
    }
    val reasons = mutableListOf<Reason>()
    val used = mutableSetOf<Int>()
    for (start in drops.indices.sortedByDescending { drops[it] }) {
      if (drops[start] <= 0 || reasons.size == MAX_REASONS) break
      val span = start until start + PHRASE_WORDS
      if (span.any { it in used }) continue
      used += span
      val phrase = words.subList(start, min(words.size, start + PHRASE_WORDS)).joinToString(" ")
      reasons += Reason(phrase, (drops[start] * 100).roundToInt() / 100f)
    }
    return Pair((100 / (1 + Math.exp(-logOdds))).roundToInt(), reasons)
  }

  private fun weight(count: Int) = if (count == 0) 0.0 else 1 + ln(count.toDouble())

  // subtracting leaves a tiny rest where nothing is left
  private fun logOdds(dot: Double, square: Double) = bias + if (square < 1e-6) 0.0 else dot / sqrt(square)

  /** The model's n-grams in one word, by position; a word is padded with a space on both sides. */
  private fun grams(word: String): List<Int> {
    val chars = " ${plain(word)} ".codePoints().toArray()
    val out = mutableListOf<Int>()
    if (chars.size == 2) return out // only accents
    for (n in 2..5) {
      for (start in 0..max(0, chars.size - n)) {
        val i = keys.binarySearch(fnv(chars, start, min(chars.size, start + n)))
        if (i >= 0) out += i
      }
      if (n >= chars.size) break // a short word counts once
    }
    return out
  }

  /** 64-bit FNV-1a over the characters, as in phone.py. */
  private fun fnv(chars: IntArray, from: Int, to: Int): Long {
    var h = -0x340d631b7bdddcdbL // 0xcbf29ce484222325
    for (i in from until to) h = (h xor chars[i].toLong()) * 0x100000001b3L
    return h
  }

  private companion object {
    const val PHRASE_WORDS = 4
    const val MAX_REASONS = 3
  }
}

/** msg_check/links.py: what makes a web address risky. Never opens a link. */
private class LinkRules(tables: Map<String, List<List<String>>>) {
  private val inText = Regex(tables.getValue("in_text")[0][0], RegexOption.IGNORE_CASE)
  private val appFile = Regex(tables.getValue("app_file")[0][0], RegexOption.IGNORE_CASE)
  private val shorteners = tables.getValue("shortener").map { it[0] }
  private val brands = tables.getValue("brand").associate { it[0] to it.drop(1) }
  private val blocked = tables.getValue("blocked").mapTo(HashSet()) { it[0] }

  fun isLink(text: String) = inText.matches(text.trim())

  fun find(text: String): List<String> =
    inText.findAll(SPACED.replace(text, "$1://")).map { it.value.trimEnd(*".,;:!?)]}…".toCharArray()) }.distinct().toList()

  fun check(url: String): LinkCheck {
    val rest = SCHEME.replace(url.trim(), "")
    val server = rest.takeWhile { it !in "/?#" }
    val path = rest.drop(server.length).substringBefore('#')
    val host = host(server)
    val labels = host.split(".")
    val flags = buildList {
      if ((0 until labels.size - 1).any { labels.drop(it).joinToString(".") in blocked }) add("blocklisted")
      if (appFile.containsMatchIn(path)) add("app_download")
      if (impersonates(host)) add("brand_mismatch")
      if (under(host, shorteners)) add("shortener")
      if (IP.matches(host)) add("ip_host")
      if (labels.any { it.startsWith("xn--") }) add("punycode")
    }
    return LinkCheck(url, host, flags)
  }

  private fun host(server: String): String {
    val address = server.substringAfterLast('@') // "bank.vn@evil.top" opens evil.top
    val name = if (address.startsWith("[")) address.drop(1).substringBefore(']', "") else address.substringBefore(':')
    val host = name.lowercase().trimEnd('.')
    return try {
      IDN.toASCII(host) // look-alike letters become xn--...
    } catch (e: IllegalArgumentException) {
      host
    }
  }

  private fun under(host: String, domains: List<String>) = domains.any { host == it || host.endsWith(".$it") }

  private fun impersonates(host: String): Boolean {
    val words = host.split('.', '-')
    val joined = host.replace("-", "")
    return brands.any { (key, official) -> (if (key.length >= 6) key in joined else key in words) && !under(host, official) } ||
      ("gov" in words && "vn" in words && !under(host, listOf("gov.vn")))
  }

  private companion object {
    val SPACED = Regex("(https?)\\s?:\\s?/\\s?/\\s?", RegexOption.IGNORE_CASE) // OCR adds spaces
    val SCHEME = Regex("^https?://", RegexOption.IGNORE_CASE)
    val IP = Regex("(\\d{1,3}\\.){3}\\d{1,3}|\\d+|0x[0-9a-f]+|.*:.*") // browsers also accept http://2130706433
  }
}
