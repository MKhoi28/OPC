# TraceOn: Spec kiểm tra tin nhắn và ảnh

Bản chốt 31/12/2026 · Người viết: backend · Frontend: Bảo Khang

## Mục tiêu và phạm vi

Phát hiện tin nhắn lừa đảo từ thông báo SMS, Zalo, Messenger, xử lý trên máy Android. Ảnh do người dùng chọn hiện được kiểm tra trên server.

- Tin nhắn bắt tự động không rời khỏi máy, không ghi vào logcat. Ngoại lệ duy nhất: khi người dùng bấm “Mở thử an toàn”, địa chỉ của liên kết đó được gửi lên server. Ảnh người dùng chủ động gửi lên server thì không lưu, không log.
- App chỉ cảnh báo, không tự chặn hay xoá.
- Phần cuộc gọi (`live_app`, `WS /ws/call`, `/calls`) giữ nguyên. Tự động kiểm tra tin nhắn trên Android không cần API server mới.

**Mô hình:** vẫn là B2B cho nhà mạng. Người dùng cài app lên máy, còn nhà mạng có console để theo dõi cuộc gọi. Tin nhắn bắt tự động được xử lý trên máy và không đưa lên console.

## Hiện trạng

- `msg_check/` và `POST /check/image` đã làm xong (22/12): QR, link, OCR (EasyOCR) và điểm rủi ro cho chữ.
- App là một app Tauri, có kiểm tra ảnh ở cả hai trang, trên nhánh `rebuild-tauri-app`.
- Đo ngày 25/12 trên 21 ảnh chụp hội thoại lừa đảo: cảnh báo 14. Số này không dùng được nữa: ngày 31/12, model cũ báo nhầm cả 3 ảnh chat bình thường và 57% SMS thật bình thường. Số mới ở phần "Model tin nhắn".
- Phần backend đã xong ngày 31/12: `analyze` bằng Kotlin, khớp bản Python trên 398 bộ tin, chạy trên Android giả lập. Xem "Bàn giao cho Khang".
- Phần frontend đã xong ngày 1/1/2027: listener, công tắc, log 7 ngày, cảnh báo và tab "Tin nhắn". Đã thử trên Android 15 giả lập. Xem "Frontend đã làm".
- Model cuộc gọi (PhoWhisper-medium) không dùng lại được cho tin nhắn.

## Phân chia công việc

| Phần | Người làm |
| --- | --- |
| `NotificationListenerService`, xin quyền, công tắc bật/tắt | Khang |
| Lưu flow và chat log, hiện cảnh báo | Khang |
| Model tin nhắn, luật kiểm tra link, hàm `analyze` | Backend |
| Nghiên cứu OCR và QR trên máy cho ảnh | Backend |

## Flow tin nhắn

Mỗi cặp app + người gửi là một flow. Khoá flow gồm package name và conversation id của thông báo, nếu không có id thì dùng tên hiển thị.

1. Listener nhận thông báo từ app trong danh sách cho phép. Bỏ qua thông báo từ nhóm chat.
2. Bỏ qua thông báo trùng hoặc cập nhật lại của cùng một tin.
3. Ghi tin vào log của flow. Xoá tin cũ hơn 7 ngày.
4. Gọi `analyze` với các tin gần nhất (đề xuất 10 tin).
5. Nếu `alert` và flow chưa được cảnh báo ở mức này, hiện thông báo cho người dùng.

Tắt công tắc thì dừng đọc ngay. Người dùng phải xoá được toàn bộ log.

## Contract giữa frontend và model

Listener chạy nền khi giao diện Vue có thể đã đóng, nên `analyze` là hàm **Kotlin** gọi trực tiếp, không phải HTTP hay JavaScript.

```kotlin
data class Msg(val text: String, val timeMs: Long)
data class Reason(val phrase: String, val score: Float)
data class LinkCheck(val url: String, val host: String, val flags: List<String>)
data class Result(
    val risk: Int,          // 0..100
    val alert: Boolean,     // risk >= 75 hoặc có cờ link nguy hiểm
    val reasons: List<Reason>,
    val links: List<LinkCheck>,
    val asks: Boolean       // có người hỏi tiền hoặc mã OTP: màn hình nhắc gọi lại, không bật alert
)

interface MessageAnalyzer {
    fun analyze(messages: List<Msg>): Result  // cũ nhất trước
}
```

Không cần bản stub nữa: bản thật đã có trong `pre-frontend/src-tauri/android/MessageAnalyzer.kt`.

Mã cờ link giữ như `SPEC-msg-check.md`: `blocklisted`, `app_download`, `brand_mismatch`, `shortener`, `ip_host`, `punycode`. Hai mã đầu tự bật `alert`. App không tự mở link để kiểm tra; khi người dùng bấm “Mở thử an toàn”, server mở thay (`POST /check/link`).

## Model tin nhắn

Dùng lại bộ phân loại trong `msg_check/text.py`: TF-IDF character n-gram và logistic regression, bỏ dấu. `python -m msg_check.phone` xuất model và luật link ra file cho Kotlin.

**Đổi dữ liệu huấn luyện (31/12).** Bỏ bộ của vietkemmai: nó gán nhãn "scam" cho cả những câu vô hại trong cuộc gọi lừa đảo, nên chat bạn bè nào cũng bị báo. Thay bằng SMS thật (2.991 tin do người gán nhãn, CC BY 4.0), bình luận mạng xã hội (ViHSD, MIT) và tin tự viết (`official.txt`, `chats.txt`).

| Đo ngày 31/12, ngưỡng 75 | Model cũ | Model mới |
| --- | --- | --- |
| 597 SMS thật giữ lại: bắt lừa đảo / báo nhầm | 58% / 57% | 83% / 4% |
| Trong đó tin có cách viết chưa từng gặp (425) | chưa đo | 54% / 5% |
| 115 đoạn chat ghép từ bình luận thật: báo nhầm | 86 | 1 |
| 3 ảnh chat thật của nhóm: báo nhầm | 3/3 | 0/3 |
| 21 ảnh lừa đảo của nhóm: cảnh báo | 14 | 8 |

- **Chỉ chấm đoạn ghép 10 tin gần nhất**, không chấm từng tin: chấm từng tin rồi lấy điểm cao nhất làm báo nhầm trên chat bình thường tăng từ 5% lên 38%.
- Đoạn chat dưới 8 từ hoặc bằng tiếng Anh không được chấm (`risk = 0`), nhưng link vẫn được kiểm tra.
- **Hỏi tiền hoặc mã OTP (`asks`, 02/01):** model thấy "chuyển em 10 triệu" là bình thường, nên luật từ khóa `text.asks` đánh dấu riêng. App hiện "Cần xem kỹ" và nhắc gọi lại, không gửi cảnh báo, kể cả khi chat dưới 8 từ. Tin của ngân hàng, nhà mạng và tin OTP có sẵn mã được bỏ qua. Trên dữ liệu không dùng để chỉnh luật: 0/352 SMS thường đang "xanh" bị đánh dấu, 4/11 ảnh lừa đảo bị sót của nhóm được đánh dấu. Bạn bè trả tiền cơm cũng bị đánh dấu.
- Phần lớn tin bị sót là quảng cáo cờ bạc và đòi nợ. Điểm yếu thật: "bạn bè" mượn tiền hay rủ chơi game trên Messenger và Discord.
- License: SMS và ViHSD cho dùng thương mại (phải ghi nguồn). Kịch bản cuộc gọi tổng hợp vẫn có câu mẫu từ vietkemmai, cần thay trước khi bán.

## Ảnh: kiểm tra ngay trên máy

App Android đọc QR và chữ bằng ML Kit rồi dùng lại luật link và model tin nhắn (`ImageCheck.kt`, `VietQr.kt`). Ảnh không rời khỏi máy. Console, iPhone và trình duyệt vẫn dùng bản server.

| Việc | Cách làm |
| --- | --- |
| Đọc QR | ML Kit Barcode Scanning, bản kèm model trong app |
| Đọc chữ tiếng Việt | ML Kit Text Recognition, bản kèm model trong app |
| VietQR | Parser và kiểm tra CRC bằng Kotlin, test đối chiếu với Python |
| Danh sách web lừa đảo | Danh sách ChongLuaDao nằm trong app (`links.tsv`) |

Kết quả trả về giữ tên trường như `SPEC-msg-check.md` để UI hiện có dùng lại được.

**Kết quả (31/12, máy giả lập Android 16):** ML Kit không kém bản server.

| | ML Kit trên máy | EasyOCR/OpenCV trên server |
| --- | --- | --- |
| Chữ sai (12 ảnh dựng sẵn) | 0,7% | 0,6% |
| Ảnh lừa đảo của nhóm được cảnh báo | 8/21 | 8/21 (cùng những ảnh đó) |
| Mã QR làm mờ, nghiêng, tối | 20/20 | 20/20 |
| Thời gian một ảnh | 0,3 đến 3 s (giả lập) | 7 đến 10 s (CPU laptop) |

Chạy app thật ở chế độ máy bay với 41 ảnh: 39 ảnh cả hai bên đều đọc được thì cảnh báo giống hệt server, nội dung mã QR cũng giống. Hai ảnh còn lại là file hỏng và ảnh 1x1 điểm: app báo không mở được. Đã thử trên điện thoại Android thật (31/12): chạy được, chưa đo thời gian.

ML Kit gửi số liệu sử dụng về Google (không gửi ảnh hay chữ trong ảnh). Điều khoản của Google buộc app phải nói với người dùng: đã ghi trong Cài đặt, mục Quyền riêng tư.

## iOS

Không làm trong đợt này vì thời gian gấp. Chỉ làm Android.

## Giới hạn và rủi ro

- Chỉ đọc được những gì thông báo hiển thị: tin bị cắt, chat tắt thông báo hoặc đang mở có thể bị sót.
- Android mới có thể che nội dung nhạy cảm như mã OTP trong thông báo.
- Quyền đọc thông báo rất nhạy cảm: phải giải thích rõ trước khi xin.
- **Xiaomi chặn listener chạy nền.** Mỗi lần cài bản mới, listener dừng và chỉ chạy lại khi bật “Background autostart” (Tự khởi chạy) cho TraceOn. Trước đây app vẫn hiện như đang bảo vệ; giờ tab Tin nhắn thử chạy lại listener, nếu vẫn bị chặn thì báo “Bảo vệ tin nhắn chưa chạy”. Bật mục này trên mọi máy Xiaomi dùng để demo.
- Đã thử trên Xiaomi 25080RABDG (HyperOS 4, Android 17, 2/1/2027): tin Zalo 1-1 giả công an có cảnh báo đỏ. Log trên máy thật chưa có tin Messenger hay nhóm Zalo nào.
- **Khi người dùng đang mở khung chat, app chat thường không gửi thông báo**, nên không phát hiện được đúng lúc họ đang nhắn. App cũng không thấy tin người dùng tự gõ.
- `src-tauri/gen/android` là thư mục Tauri sinh ra. Đặt code Kotlin trong `src-tauri/android/`; `build.rs` chép sang mỗi lần build (như `Alarm.kt`), không cần Tauri plugin.

## Tiêu chí hoàn thành

- Phát hiện ít nhất 80% tin lừa đảo và báo nhầm không quá 20%. Đạt trên SMS thật (83% / 4%), **chưa đạt** trên ảnh hội thoại của nhóm (8/21).
- `analyze` chạy dưới 200 ms trên điện thoại thật. Trên giả lập: thường 10 ms, chậm nhất 148 ms. Trên Galaxy A31 (Android 12, 1/1/2027, 398 bộ tin): thường 5 ms, 95% dưới 181 ms, chậm nhất 224 ms, nạp model 0,35 s; điểm khớp Python cả 398.
- Bật chế độ máy bay, việc phân tích vẫn hoạt động.

## Đã chốt

- Log tin nhắn giữ 7 ngày trong bộ nhớ riêng của app, quá hạn thì xoá.
- Chỉ phân tích chat 1-1, bỏ qua thông báo từ nhóm chat.

## Bàn giao cho Khang

1. Lấy thư mục `generated/` (`model.bin`, `links.tsv`, `cases.tsv`, `codes.tsv`) từ backend, chép vào `pre-frontend/src-tauri/android/generated/`. Nó không nằm trong git vì chứa trọng số model. Thiếu nó thì build Android dừng và báo thiếu file.
2. Gọi model từ listener, **không gọi trên UI thread**: lần đầu phải nạp model, trên giả lập mất khoảng 2 giây.

```kotlin
val result = LocalAnalyzer.get(applicationContext).analyze(last10) // List<Msg>, cũ nhất trước
if (result.alert) { /* hiện cảnh báo nếu flow chưa được cảnh báo */ }
```

3. Chỉ đưa vào nội dung tin nhận được. Không ghép tên người gửi hay tên app vào `text`: model sẽ chấm cả những chữ đó.
4. File Kotlin mới đặt trong `src-tauri/android/`, rồi thêm vào danh sách `copies` trong `build.rs`. Thẻ `<service>` trong manifest thêm vào danh sách `ANDROID` cùng file.
5. `reasons` có thể rỗng khi cảnh báo đến từ link: lúc đó hiện `links[].flags`.
6. App cài từ file APK trên Android 13 trở lên có thể bị chặn quyền đọc thông báo. Người dùng mở Cài đặt, Ứng dụng, TraceOn, menu ba chấm, "Cho phép cài đặt bị hạn chế".
7. Kiểm tra model sau khi build: `gradlew :app:testUniversalDebugUnitTest` trong `src-tauri/gen/android`.

## Frontend đã làm

`MessageGuard.kt` (listener, cảnh báo), `MessageLog.kt` (flow, log), `MessagePage.kt` (cầu nối với `src/phone/messages.ts`), tab `Messages.vue`.

- **SMS đọc từ app SMS mặc định của máy**, không theo danh sách cố định: nhiều máy dùng Truecaller hay Google Messages.
- Chỉ đọc tin đến sau khi người dùng bật. Bật lại hoặc xoá log thì tính lại từ lúc đó.
- "Cảnh báo ở mức này" là lý do cảnh báo: điểm từ 75, link tải app, link trong danh sách đen. Mỗi flow cảnh báo một lần cho mỗi lý do trong 7 ngày.
- Tin trùng: cùng nội dung, cách nhau dưới 1 phút.
- Android tắt app giữa lúc đang chấm thì chấm tiếp khi listener chạy lại.
- Log nằm ngoài vùng Android sao lưu lên tài khoản Google. Mỗi ngày có một job xoá tin quá 7 ngày, cả khi công tắc tắt.
- **Chưa giải quyết: nhóm chat Zalo.** SMS và Messenger ghi rõ thông báo nào là nhóm, Zalo thì không (bản 26.12.02, cùng một kênh, không có cờ nhóm), nên tin nhóm Zalo hiện vẫn được đọc. Cần xem thông báo nhóm thật để tìm cách phân biệt.
