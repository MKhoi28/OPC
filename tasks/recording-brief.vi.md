# Hướng dẫn ghi âm: cuộc gọi đóng vai để huấn luyện (hạn chót: Chủ nhật 16/11/2026, 22:00)

**Vì sao cần:** mô hình mới chỉ nghe giọng người thật trong các cuộc gọi bình thường, nên nó học sai rằng "giọng thật = an toàn" và bỏ sót một nửa số cuộc gọi lừa đảo đóng vai. Các cuộc gọi lần này dạy nó nhận ra lừa đảo bằng giọng người thật. Chúng chỉ dùng để **huấn luyện**; 20 cuộc gọi đã có vẫn giữ làm bộ kiểm tra.

## Quy tắc bắt buộc: chỉ dùng người nói mới
Không ai từng nói trong 20 cuộc gọi kiểm tra được tham gia, kể cả vai người nghe máy: **an, khang, khoa, khoi, linh, ngan, nguyen, phu, tuan**. Chỉ cần một người trong số này nói là bộ kiểm tra không còn sạch, và ta mất con số duy nhất trung thực về giọng thật để trình bày khi pitch.
- Ít nhất **4 người nói mới**, càng nhiều càng tốt (nhiều giọng thì mô hình ít học thuộc lòng). Có cả nam và nữ, khác vùng miền nếu được.
- Mỗi người nói phải **đồng ý** (một tin nhắn hoặc một câu ghi âm là đủ) cho phép dùng giọng của mình để huấn luyện, kiểm tra và demo.
- Dùng biệt danh làm mã người nói, không dùng họ tên đầy đủ. Gửi mình biệt danh và xác nhận đồng ý của từng người.

## Cần ghi gì: 20 cuộc gọi
| Mã | Nhãn | Kịch bản | Số lượng |
|---|---|---|---|
| rp-021–022 | lừa đảo | `fake_police` (giả công an) | 2 |
| rp-023–024 | lừa đảo | `fake_bank` (giả ngân hàng) | 2 |
| rp-025–026 | lừa đảo | `fake_delivery_fee` (giả phí giao hàng) | 2 |
| rp-027–028 | lừa đảo | `prize_lottery` (trúng thưởng) | 2 |
| rp-029–030 | lừa đảo | `relative_emergency` (người thân gặp nạn) | 2 |
| rp-031–032 | lừa đảo | `fake_telco` (giả nhà mạng) | 2 |
| rp-033–034 | lừa đảo | `investment_job` (đầu tư / việc làm online) | 2 |
| rp-035–036 | bình thường | `bank_reminder` (ngân hàng thật nhắc thanh toán, không yêu cầu chuyển tiền) | 2 |
| rp-037–038 | bình thường | `delivery` (shipper thật hỏi địa chỉ, chỉ thu tiền khi giao) | 2 |
| rp-039–040 | bình thường | `customer_service` hoặc `family` (chăm sóc khách hàng hoặc gia đình) | 2 |

Các cuộc gọi bình thường rất quan trọng: chúng nghe giống lừa đảo nhưng không phải, để mô hình học được sự khác biệt thay vì "nghe thấy chữ tiền = báo động".

## Cách ghi
- **Gọi điện thoại thật**, ghi âm trên một máy (app ghi âm cuộc gọi, hoặc bật loa ngoài và dùng máy thứ hai ghi lại): giống cách ghi 20 cuộc trước, để âm thanh nghe như qua đường dây điện thoại.
- Mỗi cuộc **1–3 phút** (20 cuộc trước chỉ 25–77 giây, quá ngắn).
- **Nói tự nhiên.** Bắt đầu từ một ý tưởng, đừng đọc kịch bản. Kẻ lừa đảo ngoài đời thường bình tĩnh, lịch sự, không phải phản diện phim hoạt hình. Có lúc người nghe tin và hỏi phải làm gì; có lúc họ nghi ngờ.
- **Rải các chiêu trò suốt cuộc gọi**: xưng danh là ai, hối thúc, đe doạ, xin mã OTP/số tài khoản, yêu cầu chuyển tiền, "đừng nói với ai". Đừng dồn hết vào câu đầu.
- Chỉ dùng tên, số điện thoại, số tài khoản và tổ chức **bịa ra**.
- Nếu lỡ cười hoặc thoát vai, cứ nói tiếp hoặc ghi lại cuộc đó. Nói chuyện ngoài lề trước hoặc sau cuộc gọi không sao; báo mình thời điểm, mình sẽ cắt bỏ.

## File cần gửi
- `rp-0NN.m4a` (hoặc `.mp4`), mỗi cuộc gọi một file.
- Mỗi cuộc gọi một dòng, gửi qua tin nhắn hoặc bảng tính: `rp-021, scam, fake_police, <biệt danh người gọi>;<biệt danh người nghe>`.
- Bản chép lời là **không bắt buộc**. Nếu không có, mình sẽ dùng PhoWhisper-large chép nháp và gắn nhãn chiêu trò; sau đó một người có mặt trong cuộc gọi nghe lại để sửa (khoảng 5 phút mỗi cuộc).

## Sau đó (phần của mình)
Chuyển đổi bằng `data_gen/roleplay.py` vào tập `train`, huấn luyện lại theo công thức s1 trên Kaggle có thêm các cuộc gọi này, rồi so với s1 trên tập val và trên 20 cuộc gọi kiểm tra (chỉ một lần, sau khi đã chọn mô hình). Mục tiêu: có mô hình mới trước thứ Ba 18/11, tập dượt vào 19–20/11.
