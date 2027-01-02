package vn.edu.hcmut.traceon

import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.util.Base64
import android.webkit.JavascriptInterface
import android.webkit.WebView
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import java.util.concurrent.Executors
import org.json.JSONArray
import org.json.JSONObject

/**
 * Checks a message screenshot or a QR photo on the phone: msg_check/check.py, with ML Kit reading the
 * image. Answers in the shape of POST /check/image (SPEC-msg-check), so the page shows both alike.
 * The image stays in memory: it is never saved, logged or sent.
 */
class ImageCheck(private val webView: WebView) {
  private val worker = Executors.newSingleThreadExecutor() // one image at a time
  private val qrReader by lazy {
    BarcodeScanning.getClient(BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build())
  }
  private val textReader by lazy { TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS) }

  /** [image]: PNG or JPEG in base64, already upright. Answers window.traceonImageChecked(id, result or null). */
  @JavascriptInterface
  fun check(id: Int, image: String) {
    worker.execute { answer(id) { check(Base64.decode(image, Base64.DEFAULT)).toString() } }
  }

  /** Opens Google's live QR scanner. Answers like [check]; undefined if the subscriber closed it. */
  @JavascriptInterface
  fun scan(id: Int) {
    val options = GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).enableAutoZoom().build()
    GmsBarcodeScanning.getClient(webView.context, options).startScan().addOnCompleteListener(worker) { scanned ->
      answer(id) { if (scanned.isCanceled) "undefined" else result(listOfNotNull(scanned.result.rawValue), null).toString() }
    }
  }

  private fun answer(id: Int, work: () -> String) {
    val answer = try {
      work()
    } catch (e: Exception) {
      "null" // not an image, no scanner, or a part that can't be read: the page says so
    }
    webView.post { webView.evaluateJavascript("traceonImageChecked($id, $answer)", null) }
  }

  private fun check(data: ByteArray): JSONObject {
    val bitmap = BitmapFactory.decodeByteArray(data, 0, data.size, BitmapFactory.Options().apply { inMutable = true })
      ?: throw IllegalArgumentException("not an image")
    val codes = Tasks.await(qrReader.process(InputImage.fromBitmap(bitmap, 0)))
      .filter { it.rawValue != null }
      .sortedBy { it.boundingBox?.top }
    val canvas = Canvas(bitmap)
    val white = Paint().apply { color = Color.WHITE }
    for (code in codes) { // so that no letters are read into the QR pattern
      val corners = code.cornerPoints ?: continue
      val shape = Path()
      corners.forEachIndexed { i, p -> if (i == 0) shape.moveTo(p.x.toFloat(), p.y.toFloat()) else shape.lineTo(p.x.toFloat(), p.y.toFloat()) }
      canvas.drawPath(shape, white)
    }
    val lines = Tasks.await(textReader.process(InputImage.fromBitmap(bitmap, 0))).textBlocks.flatMap { it.lines }
    val text = joinLines(lines.mapNotNull { l -> l.boundingBox?.let { Piece(it.left, it.top, it.bottom, l.text) } })
    return result(codes.mapNotNull { it.rawValue }.distinct(), text)
  }

  private fun result(codes: List<String>, text: String?): JSONObject {
    val analyzer = LocalAnalyzer.get(webView.context)
    val scored = text?.let(analyzer::scoreText)
    val links = text?.let(analyzer::checkLinks).orEmpty().map(::linkJson)
    val qrCodes = codes.map { qrCode(it, analyzer) }
    return JSONObject()
      .put("alert", (scored?.first ?: 0) >= ALERT_AT || (qrCodes + links).any { it.getBoolean("alert") })
      .put("qr_codes", JSONArray(qrCodes))
      .put("text", text ?: JSONObject.NULL)
      .put("text_risk", scored?.first ?: JSONObject.NULL)
      .put("reasons", reasonsJson(scored?.second.orEmpty()))
      .put("asks", text != null && analyzer.asks(text))
      .put("links", JSONArray(links))
  }

  private fun qrCode(data: String, analyzer: LocalAnalyzer): JSONObject {
    val vietqr = parseVietQr(data)
    val link = if (vietqr == null) analyzer.checkLink(data)?.let(::linkJson) else null
    val flags = buildList {
      if (vietqr?.checksumOk == false) add(flag("vietqr_bad_checksum", true))
      // never alerts alone: on notes of a few words the model is often wrong
      if ((vietqr?.note?.let(analyzer::scoreText)?.first ?: 0) >= ALERT_AT) add(flag("scam_text", false))
    }
    return JSONObject()
      .put("type", if (vietqr != null) "vietqr" else if (link != null) "link" else "other")
      .put("data", data)
      .put("link", link ?: JSONObject.NULL)
      .put("vietqr", vietqr?.let { payment(it, analyzer.bank(it.bin)) } ?: JSONObject.NULL)
      .put("flags", JSONArray(flags))
      .put("alert", flags.any { it.getBoolean("alert") } || link?.getBoolean("alert") == true)
  }

  private fun payment(q: VietQr, bank: String) = JSONObject()
    .put("bank", bank)
    .put("bin", q.bin)
    .put("account", q.account)
    .put("name", q.name ?: JSONObject.NULL)
    .put("amount", q.amount ?: JSONObject.NULL)
    .put("currency", q.currency)
    .put("note", q.note ?: JSONObject.NULL)
    .put("checksum_ok", q.checksumOk)
}

/** A link as the page knows it; MessageLog uses these too. */
fun linkJson(l: LinkCheck): JSONObject {
  val flags = l.flags.map { flag(it, it in ALERTING) }
  return JSONObject().put("url", l.url).put("host", l.host).put("flags", JSONArray(flags))
    .put("alert", flags.any { it.getBoolean("alert") })
}

fun reasonsJson(reasons: List<Reason>) =
  JSONArray(reasons.map { JSONObject().put("phrase", it.phrase).put("score", it.score.toDouble()) })

/** The page has its own words for every code here, so there is no message. */
private fun flag(code: String, alert: Boolean) = JSONObject().put("code", code).put("message", "").put("alert", alert)

data class Piece(val left: Int, val top: Int, val bottom: Int, val text: String)

/** msg_check/ocr.py's join_lines: pieces at the same height are one line, read from the left. */
fun joinLines(pieces: List<Piece>): String? {
  val lines = mutableListOf<Pair<Double, MutableList<Piece>>>() // middle of the line, its pieces
  for (p in pieces.sortedBy { it.top + it.bottom }) {
    val middle = (p.top + p.bottom) / 2.0
    val last = lines.lastOrNull()
    if (last != null && middle - last.first < (p.bottom - p.top) / 2.0) last.second += p else lines += Pair(middle, mutableListOf(p))
  }
  return lines.joinToString("\n") { (_, line) -> line.sortedBy { it.left }.joinToString(" ") { it.text } }.trim().ifEmpty { null }
}
