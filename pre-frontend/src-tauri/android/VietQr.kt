package vn.edu.hcmut.traceon

data class VietQr(
  val bin: String,
  val account: String,
  val name: String?,
  val amount: Long?, // null: the payer types it in
  val currency: String,
  val note: String?,
  val checksumOk: Boolean, // false: the code was edited after it was made
)

/** msg_check/qr.py's parse_vietqr: the transfer a VietQR code asks for, or null if it isn't one. */
fun parseVietQr(data: String): VietQr? {
  val top = fields(data) ?: return null
  val account = fields(top["38"] ?: "") ?: return null
  if (account["00"] != "A000000727") return null // the VietQR application ID
  val to = fields(account["01"] ?: "").orEmpty()
  val currency = top["53"] ?: ""
  return VietQr(
    bin = to["00"] ?: "",
    account = to["01"] ?: "",
    name = top["59"]?.ifEmpty { null },
    amount = top["54"]?.takeIf { AMOUNT.matches(it) }?.substringBefore('.')?.toLongOrNull(),
    currency = if (currency == "704") "VND" else currency,
    note = fields(top["62"] ?: "")?.get("08")?.ifEmpty { null },
    // the checksum covers everything before its own four characters
    checksumOk = data.dropLast(4).endsWith("6304") && checksum(data.dropLast(4)) == data.takeLast(4).uppercase(),
  )
}

private val AMOUNT = Regex("[0-9]+(\\.[0-9]*)?")
private val SIZE = Regex("[0-9]{2}")

/** Splits EMVCo tag-length-value data; null if the lengths don't add up. */
private fun fields(data: String): Map<String, String>? {
  val out = mutableMapOf<String, String>()
  var i = 0
  while (i < data.length) {
    if (i + 4 > data.length) return null
    val size = data.substring(i + 2, i + 4).takeIf { SIZE.matches(it) }?.toInt() ?: return null
    if (i + 4 + size > data.length) return null
    out[data.substring(i, i + 2)] = data.substring(i + 4, i + 4 + size)
    i += 4 + size
  }
  return out
}

/** CRC-16/CCITT-FALSE. */
private fun checksum(data: String): String {
  var crc = 0xFFFF
  for (b in data.toByteArray()) {
    crc = crc xor ((b.toInt() and 0xFF) shl 8)
    repeat(8) { crc = if (crc and 0x8000 != 0) (crc shl 1) xor 0x1021 else crc shl 1 }
  }
  return "%04X".format(java.util.Locale.ROOT, crc and 0xFFFF)
}
