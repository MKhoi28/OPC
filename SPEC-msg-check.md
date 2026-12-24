# Spec: msg-check (reported images)

## Objective
Subscribers report suspicious messages and QR codes to their operator as images: a screenshot, or a photo of a poster or a screen. The operator's fraud team uploads the image in the console, and the backend says what every QR code in it really does, reads the message text, scores it, and gives reasons. Same B2B setting as calls (SPEC.md decisions 15 and 18): a person decides, nothing is blocked automatically.

It is separate from the call model: CPU only, off-the-shelf parts, served by the `live-app` server. Two steps:
- **T24: QR codes and links.** Rules only, no model.
- **T25: message text.** OCR, a small text classifier, and the T24 link rules on links found in the text.

The response below already has the T25 fields, so the console can be built once. Until T25 ships they are empty (`null` or `[]`).

## API contract (for the frontend teammate)
**`POST /check/image?token=<API_TOKEN>`**
- **Body:** the raw image file (no multipart form), PNG or JPEG, at most 5 MiB and 25 megapixels.
- **Header:** `Content-Type: image/png` or `image/jpeg`. The server checks the bytes themselves, not just this header.
- **Token and CORS:** same rules as `GET /calls`; origins come from `ALLOWED_ORIGINS`.
- **Time:** under 1 s for QR codes; up to about 5 s once OCR is on (T25). Show a spinner.

```js
const res = await fetch(`${base}/check/image?token=${token}`, {
  method: "POST",
  headers: { "Content-Type": file.type },  // a File from <input type="file"> or a paste
  body: file,
});
```

**Response 200:**
| Field | Meaning |
|---|---|
| `alert` | `true` if anything in the image alerts on its own: a QR code, a link, or the text (`text_risk ≥ 75`). Same wording as calls: *"High scam risk — escalate to administrator"* |
| `qr_codes` | every QR code found, in reading order (top to bottom); `[]` if none |
| `text` | T25: the message text read from the image, lines joined by `\n`; `null` if there is none |
| `text_risk` | T25: 0–100, how scam-like the text is; `null` if there is no text |
| `reasons` | T25: the phrases that pushed `text_risk` up, strongest first: `[{"phrase", "score"}]`, like call flags |
| `links` | T25: a link check (below) for every link found in the text |

**A QR code:**
| Field | Meaning |
|---|---|
| `type` | `"link"`, `"vietqr"` (a bank transfer code) or `"other"` (plain text, Wi-Fi, …) |
| `data` | the decoded content, unchanged |
| `link` | for `link`: a link check; otherwise `null` |
| `vietqr` | for `vietqr`: `{"bank", "bin", "account", "name", "amount", "currency", "note", "checksum_ok"}`; `amount` is `null` when the payer types it in, `name` is `null` when the code doesn't carry one; otherwise `null` |
| `flags` | why it is risky: `[{"code", "message", "alert"}]`, `[]` if nothing was found |
| `alert` | `true` if any of its flags (or its link's flags) alerts on its own |

**A link check:** `{"url", "host", "flags": [...], "alert"}`.

**Flag codes.** New codes may be added later: for a code you don't know, show its `message`.
| `code` | When | Alerts on its own |
|---|---|---|
| `blocklisted` | the host is on the ChongLuaDao list of scam sites | yes |
| `app_download` | the link downloads an app or program (`.apk`, `.exe`, …) | yes |
| `vietqr_bad_checksum` | the VietQR checksum is wrong: the code was edited by hand | yes |
| `scam_text` | T25: the VietQR transfer note reads like a scam (score ≥ 75) | yes |
| `brand_mismatch` | a bank or government name in a host that isn't its official domain | no |
| `shortener` | a link shortener (bit.ly, tinyurl.com, …) hides the real address | no |
| `ip_host` | the host is a bare IP address | no |
| `punycode` | the host uses look-alike letters (`xn--`) | no |

**Errors** (FastAPI's usual body, `{"detail": "..."}`):
| Status | `detail` |
|---|---|
| 401 | `bad token` |
| 413 | `image over 5 MiB` or `image over 25 megapixels` |
| 415 | `not a PNG or JPEG image` (also for an empty or unreadable body) |

An image with no QR code and no text is not an error: 200 with `alert: false` and empty fields.

### Examples (use them as mock data until the endpoint exists)
A transfer code whose amount was edited after it was made (T24):
```json
{"alert": true,
 "qr_codes": [{"type": "vietqr",
   "data": "00020101021238540010A00000072701240006970436011001234567890208QRIBFTTA5303704540790000005802VN62120808nop phat63047C40",
   "link": null,
   "vietqr": {"bank": "Vietcombank", "bin": "970436", "account": "0123456789", "name": null,
              "amount": 9000000, "currency": "VND", "note": "nop phat", "checksum_ok": false},
   "flags": [{"code": "vietqr_bad_checksum", "message": "The checksum is wrong: this payment code was edited by hand.", "alert": true}],
   "alert": true}],
 "text": null, "text_risk": null, "reasons": [], "links": []}
```
A shortened link (T24, no alert):
```json
{"alert": false,
 "qr_codes": [{"type": "link", "data": "https://bit.ly/3xYzAbc",
   "link": {"url": "https://bit.ly/3xYzAbc", "host": "bit.ly",
            "flags": [{"code": "shortener", "message": "A link shortener hides the real address.", "alert": false}],
            "alert": false},
   "vietqr": null, "flags": [], "alert": false}],
 "text": null, "text_risk": null, "reasons": [], "links": []}
```
A message screenshot (T25):
```json
{"alert": true, "qr_codes": [],
 "text": "Vietcombank: Tai khoan cua quy khach bi tam khoa.\nXac thuc ngay tai vietcombank-xacthuc.example de tranh bi phong toa.",
 "text_risk": 93,
 "reasons": [{"phrase": "tam khoa", "score": 0.41}, {"phrase": "xac thuc ngay", "score": 0.33}],
 "links": [{"url": "http://vietcombank-xacthuc.example", "host": "vietcombank-xacthuc.example",
            "flags": [{"code": "brand_mismatch", "message": "Uses the name Vietcombank, but this is not Vietcombank's website.", "alert": false}],
            "alert": false}]}
```

## Behaviour
- **QR decoding:** OpenCV's `QRCodeDetector` (multi-code). If it misses photographed codes, OpenCV's contrib WeChat detector is the fallback; that needs `opencv-contrib-python`, so ask before adding it.
- **VietQR:** the EMVCo tag-length-value format. The bank name comes from a BIN table; the checksum is CRC-16/CCITT-FALSE over everything up to and including `6304`.
- **Links:** parsed from QR codes (T24) and from the text (T25), then checked by the rules above. Official domains for `brand_mismatch` are a short allowlist in `msg_check/links.py`. The ChongLuaDao blocklist (CC0, mirrored by `vn-badsite-filter`) is downloaded ahead of time and looked up locally, never per request.
- **The server never opens a link.** Fetching one could reach the internal network, or tell the scammer that the link was clicked.
- **Text risk (T25):** OCR (EasyOCR or PaddleOCR, picked by a spike), then TF-IDF character n-grams and logistic regression trained on vietkemmai's `scamtext_dataset.txt`. Character n-grams tolerate OCR's single-letter mistakes. `text_risk` = scam probability × 100; `reasons` are the n-gram phrases with the largest weights in this text.
- **Privacy:** the image is processed in memory and dropped. Neither the image nor its text is saved or logged.

## Tech Stack
OpenCV (`cv2`, already installed), scikit-learn (T25), EasyOCR or PaddleOCR (T25, both already in `.venv`), FastAPI (the `live-app` server). The `[msg]` extra in `pyproject.toml` lists them.

## Commands
```powershell
python -m live_app --stub --port 8000     # /check/image works in stub mode too: it doesn't use the call model
curl --data-binary "@q-001.png" -H "Content-Type: image/png" "http://localhost:8000/check/image?token=dev"
pytest -q tests/msg_check
python -m msg_check.evaluate samples/messages    # T25: alert rate on the team's test images
```

## Project Structure
```
msg_check/
  qr.py        decode QR codes; parse VietQR
  links.py     link rules, allowlist, blocklist lookup
  ocr.py       T25: image -> text
  text.py      T25: train and score the text classifier
  evaluate.py  T25: metrics on samples/messages
live_app/server.py   POST /check/image (thin: checks the body, calls msg_check); CORS also allows POST
tests/msg_check/
```

## Testing Strategy
- pytest, offline. VietQR parsing and checksums on codes generated in the test with invented accounts; each link rule has a passing and a failing case; the classifier on a tiny fixed training set; the pipeline with a fake OCR.
- API tests with FastAPI `TestClient`: a good image, a bad token, a non-image body, an oversized body.
- Manual: every QR code in the team's test images (`samples/messages/`, due 2026-11-10) is decoded, photos included.

## Boundaries
- **Always:** require the token; check the size and type from the bytes; keep the flag codes stable once the console uses them.
- **Ask first:** new dependencies (the contrib WeChat detector, a new OCR engine); changing the response shape after the frontend teammate starts on it; storing images.
- **Never:** open, fetch or preview a link; save or log images or their text; block or report a number automatically.

## Success Criteria
1. Every QR code in the team's test images is decoded, photos included.
2. Team test screenshots (T25): ≥ 80% of scams alerted, ≤ 20% false alarms (the call targets); held-out vietkemmai accuracy reported.
3. OCR takes ≤ 5 s per screenshot on CPU.
4. A bad token, a non-image body and an oversized body are rejected cleanly; `/docs` shows the endpoint.
5. The frontend teammate can build the upload view from this API section and its examples alone.
