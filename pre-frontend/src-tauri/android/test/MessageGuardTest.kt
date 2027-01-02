package vn.edu.hcmut.traceon

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MessageGuardTest {
  @Test
  fun aMessagePostedAgainIsNotNew() {
    assertTrue(isRepeat(Msg("ok", 1_000), Msg("ok", 1_000)))
    assertTrue(isRepeat(Msg("ok", 1_000), Msg("ok", 20_000)))
    assertFalse(isRepeat(Msg("ok", 1_000), Msg("ok", 90_000)))
    assertFalse(isRepeat(Msg("ok", 1_000), Msg("oke", 1_000)))
  }

  @Test
  fun eachReasonToAlertIsItsOwnKind() {
    fun result(risk: Int, vararg flags: String) =
      Result(risk, risk >= ALERT_AT || flags.any { it in ALERTING }, emptyList(), listOf(LinkCheck("a.vn", "a.vn", flags.toList())), asks = false)
    assertEquals(0, alertKinds(result(74, "shortener", "brand_mismatch")))
    assertEquals(1, alertKinds(result(75)))
    assertEquals(3, alertKinds(result(90, "app_download")))
    assertEquals(4, alertKinds(result(0, "blocklisted")))
    // a flag that starts to alert needs a kind here, or nobody is warned about it
    for (flag in ALERTING) assertTrue(flag, alertKinds(result(0, flag)) != 0)
  }
}
