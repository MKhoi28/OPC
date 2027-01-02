package vn.edu.hcmut.traceon

import java.io.File
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone must answer as Python does: cases.tsv holds msg_check/phone.py's answers. */
class MessageAnalyzerTest {
  private val dir = File("../../../android/generated")
  private val analyzer = LocalAnalyzer(File(dir, "model.bin").inputStream(), File(dir, "links.tsv").inputStream())

  @Test
  fun answersLikePython() {
    val rows = File(dir, "cases.tsv").readLines().map { it.split('\t') }
    assertTrue(rows.size > 300)
    val wrong = rows.mapNotNull { row ->
      val (messages, risk, alert, scores, links) = row
      val r = analyzer.analyze(messages.split("␞").map { Msg(it, 0) })
      val wanted = scores.split("|").filter { it.isNotEmpty() }.map { it.toFloat() }
      val same = abs(r.risk - risk.toInt()) <= 1 &&
        (r.alert == alert.toBoolean() || abs(risk.toInt() - 75) <= 1) &&
        r.reasons.size == wanted.size && r.reasons.zip(wanted).all { (a, b) -> abs(a.score - b) < 0.02f } &&
        r.links.joinToString("|") { (listOf(it.host) + it.flags).joinToString(" ") } == links &&
        r.asks == row[5].toBoolean()
      if (same) null else "$messages\n  python: $risk $alert $scores $links ${row[5]}\n  kotlin: $r"
    }
    assertEquals("${wrong.size} of ${rows.size} differ:\n${wrong.take(5).joinToString("\n")}", 0, wrong.size)
  }

  @Test
  fun longChatIsFast() {
    val long = List(10) { Msg("Tài khoản của quý khách bị khóa, vui lòng đọc mã OTP để xác minh ngay hôm nay nhé ".repeat(5), 0) }
    analyzer.analyze(long) // the first run compiles
    val start = System.nanoTime()
    analyzer.analyze(long)
    assertTrue((System.nanoTime() - start) / 1e6 < 200)
  }
}
