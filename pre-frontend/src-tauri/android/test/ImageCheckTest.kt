package vn.edu.hcmut.traceon

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ImageCheckTest {
  /** codes.tsv holds msg_check/qr.py's answers. */
  @Test
  fun readsVietQrLikePython() {
    val rows = File("../../../android/generated/codes.tsv").readLines().map { it.split('\t') }
    assertTrue(rows.size > 10)
    for (row in rows) {
      val q = parseVietQr(row[0])
      val got = q?.let { listOf(it.bin, it.account, it.name, it.amount, it.currency, it.note, it.checksumOk) }.orEmpty()
      assertEquals(row[0], row.drop(1), got.map { v -> v?.toString()?.replaceFirstChar { if (v is Boolean) it.uppercaseChar() else it } ?: "" })
    }
  }

  @Test
  fun joinsPiecesInReadingOrder() {
    val pieces = listOf(Piece(200, 13, 33, "thông tin"), Piece(10, 60, 80, "dòng hai"), Piece(10, 10, 30, "cập nhật"))
    assertEquals("cập nhật thông tin\ndòng hai", joinLines(pieces))
    assertNull(joinLines(emptyList()))
  }
}
