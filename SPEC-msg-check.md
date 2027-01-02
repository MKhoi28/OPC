# Spec: msg-check (reported images)

## Objective
Subscribers report suspicious messages and QR codes to their operator as images: a screenshot, or a photo of a poster or a screen. The operator's fraud team uploads the image in the console, and the backend says what every QR code in it really does, reads the message text, scores it, and gives reasons. Same B2B setting as calls (SPEC.md decisions 15 and 18): a person decides, nothing is blocked automatically.

It is separate from the call model: CPU only, off-the-shelf parts, served by the `live-app` server. Two steps:
- **T24: QR codes and links.** Rules only, no model.
- **T25: message text.** OCR, a small text classifier, and the T24 link rules on links found in the text.

Both are built (2026-12-22). They have not been measured on real screenshots yet: `samples/messages/` was never delivered.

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
| `asks` | `true` if a person asks for money or a code in the text (word rules, `text.asks`). Never alerts; the page then says "Cần xem kỹ" and tells the reader to call them back |
| `text_risk` | T25: 0–100, how scam-like the text is; `null` if there is no text, if the text is English (the classifier only learned Vietnamese), or if the server has no training data to score it with (`text` is then still filled) |
| `reasons` | T25: up to 3 phrases of 4 words that pushed `text_risk` up, strongest first: `[{"phrase", "score"}]`; `score` is how far the log-odds fall without the phrase, so it can be above 1 |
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
| `scam_text` | T25: the VietQR transfer note reads like a scam (score ≥ 75) | no: on notes of a few words the classifier is often wrong ("ung ho quy lop" scores 77) |
| `brand_mismatch` | a bank or government name in a host that isn't its official domain | no |
| `shortener` | a link shortener (bit.ly, tinyurl.com, …) hides the real address | no |
| `ip_host` | the host is a bare IP address | no |
| `punycode` | the host uses look-alike letters (`xn--`) | no |

**`POST /check/link?token=<API_TOKEN>`** opens a link in a sandbox, when someone asks for it ("Mở thử an toàn").
- **Body:** the address as plain text, at most 4096 bytes. Up to about 12 s.
- **Response 200:** the same object as an entry of `links`, for the page the link really leads to after redirects. Extra `flags`:

| `code` | Alerts | Meaning |
|---|---|---|
| `app_download` | yes | the link, or a link on its page, downloads an app or program |
| `fake_login` | yes | the page asks for a password, code or card and uses a bank's or agency's name on another site |
| `asks_secret` | no | the page asks for a password, code or card, without such a name |
| `unopened` | no | the page could not be opened (gone, refused, too slow, or not on the public web) |
| `unseen` | no | the page is drawn by scripts, which the sandbox doesn't run |

**Errors** (FastAPI's usual body, `{"detail": "..."}`):
| Status | `detail` |
|---|---|
| 401 | `bad token` |
| 413 | `image over 5 MiB` or `image over 25 megapixels` |
| 415 | `not a PNG or JPEG image` (also for an empty or unreadable body) |
| 503 | `image check not installed: pip install -e .[msg]` |

An image with no QR code and no text is not an error: 200 with `alert: false` and empty fields.

### Examples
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
- **QR decoding:** OpenCV's `QRCodeDetectorAruco` and `QRCodeDetector`, results merged. On 20 simulated bad photos (skewed, blurred, dark) they read 16 and 8 alone, 17 together.
- **VietQR:** the EMVCo tag-length-value format. The bank name comes from a BIN table; the checksum is CRC-16/CCITT-FALSE over everything up to and including `6304`.
- **Links:** parsed from QR codes (T24) and from the text (T25), then checked by the rules above. Official domains for `brand_mismatch` are a short allowlist in `msg_check/links.py`. The ChongLuaDao blocklist (CC0, mirrored by `vn-badsite-filter`) ships as `msg_check/blocklist.txt` and is looked up locally. **The mirror stopped updating in April 2025**, so newer scam sites are not in it.
- **The server opens a link only when asked to** (`visit.py`, 2027-01-02). It downloads the page as text and never runs it: no browser, no cookies, nothing saved, at most 1 MB and 12 s. It connects only to public addresses on ports 80 and 443, checked again at every redirect, so a link can't reach the internal network. The scammer's site does see a visit, from the server's address and not the subscriber's.
- **What the sandbox misses:** pages drawn by scripts (`unseen`), sites that refuse servers (`unopened`), and scams that ask for none of the above, such as a fake shop. An open page with no flag is not proof that it is safe. On 30 well-known sites it gave no false alert (2027-01-02); f-droid.org alerts, because it offers an `.apk`. It has not been measured on live scam sites.
- **Text risk (T25):** EasyOCR, then TF-IDF character n-grams and logistic regression, accents removed. Trained on real SMS and social media comments (`data/messages/`, sources in `msg_check/text.py`), messages and chats we wrote (`msg_check/official.txt`, `chats.txt`) and parts of each synthetic call (`data/scripts`). It trains when the server starts (about 5 s), so there is no model file; without `data/messages/` the text is returned unscored. `text_risk` = scam probability × 100.
- **OCR spike (2026-12-22):** 5 rendered screenshots, laptop CPU. EasyOCR: 1–7% character errors, about 3.3 s each. PaddleOCR `vi`: 11–19%, 0.6 s, because its model lacks most Vietnamese accents.
- **Text risk, measured 2026-12-22:** held-out messages (20%, repeats removed): 93% accuracy; at 75, 85% of scams alert and 3% of normal messages. Simulated 3-message screenshots: 87% and 1%. **Known weakness:** the dataset is chat and call lines, not official SMS. Of 6 hand-written normal messages, 2 alerted: an OTP notice (81) and a Viettel plan reminder (93).
- **Text risk, measured 2026-12-25** at 75, on held-out text, before → after adding the official messages and synthetic calls: normal conversations alerting 27/92 → 4/92, scam conversations 71/97 → 80/97; normal official messages alerting 18/36 → 7/36, fake ones 30/36 → 27/36; vietkemmai's messages unchanged (85% and 2%). The conversations and official messages are AI-written, so real screenshots may do worse.
- **Text risk, measured 2026-12-31: the numbers above were misleading.** On real text the model trained on vietkemmai's messages alerted on 57% of normal SMS, 86 of 115 normal chats and all 3 of our own chat screenshots, because that dataset labels harmless lines of scam calls as scam. It was replaced (see `SPEC-msg-guard.md`): 83% of scam and 4% of normal held-out real SMS alert, 1 of 115 chats, 0 of 3 screenshots. Team scam screenshots: 14 → 8 of 21; the misses are mostly friends borrowing money or talking about games.
- **Team screenshots, 2026-12-25** (21 scam conversations, one screenshot each): 16 alerted before that change, 14 after. The misses are friends borrowing money or sending a short link. No normal screenshots or QR photos measured yet. Median 7.4 s per image on the laptop.
- **On Android** the app checks images on the phone instead, with the same rules and the same response shape: see [SPEC-msg-guard.md](SPEC-msg-guard.md).
- **Privacy:** the image is processed in memory and dropped. Neither the image nor its text is saved or logged.

## Tech Stack
OpenCV (`cv2`), Pillow, scikit-learn, EasyOCR, FastAPI (the `live-app` server). The `[msg]` extra in `pyproject.toml` lists them.

## Commands
```powershell
python -m live_app --stub --port 8000     # /check/image works in stub mode too: it doesn't use the call model
curl --data-binary "@q-001.png" -H "Content-Type: image/png" "http://localhost:8000/check/image?token=dev"
pytest -q tests/msg_check
python -m msg_check.evaluate samples/messages   # QR codes read, scams alerted, false alarms, the misses
```

## Project Structure
```
msg_check/
  check.py       one image -> the response above
  qr.py          decode QR codes; parse VietQR
  links.py       link rules, official domains, blocklist lookup
  visit.py       opens a link in a sandbox
  blocklist.txt  ChongLuaDao's scam sites (CC0, April 2025)
  ocr.py         T25: image -> text
  text.py        T25: train and score the text classifier
  evaluate.py    score the team's test images (labels.csv, <id>.png|jpg, <id>.txt per QR image)
live_app/server.py   POST /check/image, /check/link (thin: checks the token and size, calls msg_check)
tests/msg_check/
```

## Testing Strategy
- pytest, offline. VietQR parsing and checksums on codes generated in the test with invented accounts; each link rule has a passing and a failing case; the classifier on a tiny fixed training set; the pipeline with a fake OCR.
- API tests with FastAPI `TestClient`: a good image, a bad token, a non-image body, an oversized body.
- Manual: every QR code in the team's test images (`samples/messages/`, due 2026-11-10) is decoded, photos included.

## Boundaries
- **Always:** require the token; check the size and type from the bytes; keep the flag codes stable once the console uses them.
- **Ask first:** new dependencies (such as another OCR engine); changing the response shape: both apps use it; storing images.
- **Never:** open, fetch or preview a link; save or log images or their text; block or report a number automatically.

## Success Criteria
1. Every QR code in the team's test images is decoded, photos included.
2. Team test screenshots (T25): ≥ 80% of scams alerted, ≤ 20% false alarms (the call targets); held-out real SMS reported.
3. OCR takes ≤ 5 s per screenshot on CPU.
4. A bad token, a non-image body and an oversized body are rejected cleanly; `/docs` shows the endpoint.
5. The frontend teammate can build the upload view from this API section and its examples alone.
